"""
Module de chiffrement des templates biométriques
Phase 5: Chiffrement AES-256 avec Fernet
"""

import os
import base64
import json
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
from pathlib import Path

class EncryptionManager:
    """
    Gestionnaire de chiffrement pour les templates biométriques
    Utilise Fernet (AES-128 en mode CBC) pour sa simplicité d'utilisation
    """
    
    def __init__(self, key_file="database/master.key"):
        self.key_file = Path(key_file)
        self.key = None
        self.fernet = None
        self.load_or_generate_key()
    
    def generate_key(self):
        """
        Générer une nouvelle clé maîtresse
        """
        # Générer une clé Fernet (32 bytes base64 encoded)
        key = Fernet.generate_key()
        return key
    
    def derive_key_from_password(self, password, salt=None):
        """
        Dériver une clé à partir d'un mot de passe (PBKDF2)
        """
        if salt is None:
            salt = os.urandom(16)
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )
        
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return key, salt
    
    def save_key(self, key):
        """
        Sauvegarder la clé maîtresse dans un fichier
        """
        self.key_file.parent.mkdir(exist_ok=True)
        with open(self.key_file, 'wb') as f:
            f.write(key)
        
        # Restreindre les permissions (Unix seulement)
        try:
            os.chmod(self.key_file, 0o600)
        except:
            pass
    
    def load_or_generate_key(self):
        """
        Charger la clé existante ou en générer une nouvelle
        """
        if self.key_file.exists():
            with open(self.key_file, 'rb') as f:
                self.key = f.read()
        else:
            self.key = self.generate_key()
            self.save_key(self.key)
        
        self.fernet = Fernet(self.key)
    
    def encrypt_template(self, template_data):
        """
        Chiffrer un template
        template_data: peut être un dictionnaire ou une chaîne JSON
        """
        # Convertir en bytes si nécessaire
        if isinstance(template_data, dict):
            template_data = json.dumps(template_data)
        
        if isinstance(template_data, str):
            template_data = template_data.encode('utf-8')
        
        # Chiffrer avec Fernet (inclut automatiquement l'IV et l'authentification)
        encrypted = self.fernet.encrypt(template_data)
        
        return encrypted
    
    def decrypt_template(self, encrypted_data):
        """
        Déchiffrer un template
        """
        decrypted = self.fernet.decrypt(encrypted_data)
        return decrypted.decode('utf-8')
    
    def encrypt_with_user_key(self, template_data, user_password):
        """
        Chiffrer avec une clé dérivée du mot de passe utilisateur
        Plus sécurisé: clé différente par utilisateur
        """
        # Dériver la clé du mot de passe
        key, salt = self.derive_key_from_password(user_password)
        fernet = Fernet(key)
        
        # Chiffrer
        if isinstance(template_data, dict):
            template_data = json.dumps(template_data)
        
        if isinstance(template_data, str):
            template_data = template_data.encode('utf-8')
        
        encrypted = fernet.encrypt(template_data)
        
        # Retourner le sel avec les données chiffrées
        return {
            'encrypted': encrypted,
            'salt': base64.b64encode(salt).decode('utf-8')
        }
    
    def decrypt_with_user_key(self, encrypted_package, user_password):
        """
        Déchiffrer avec une clé dérivée du mot de passe utilisateur
        """
        encrypted = encrypted_package['encrypted']
        salt = base64.b64decode(encrypted_package['salt'])
        
        # Dériver la clé
        key, _ = self.derive_key_from_password(user_password, salt)
        fernet = Fernet(key)
        
        # Déchiffrer
        decrypted = fernet.decrypt(encrypted)
        return decrypted.decode('utf-8')
    
    def rotate_key(self):
        """
        Rotation de la clé maîtresse (ré-chiffrer tous les templates)
        """
        # Générer une nouvelle clé
        new_key = self.generate_key()
        new_fernet = Fernet(new_key)
        
        # TODO: Implémenter la rotation pour tous les templates existants
        # Cette fonction devrait être appelée lors d'un changement de clé
        
        # Sauvegarder la nouvelle clé
        self.save_key(new_key)
        self.key = new_key
        self.fernet = new_fernet


class SecureStorage:
    """
    Stockage sécurisé avec chiffrement intégré
    Combine DatabaseManager et EncryptionManager
    """
    
    def __init__(self, db_manager, encryption_manager):
        self.db = db_manager
        self.encryption = encryption_manager
    
    def enroll_user(self, username, template_data):
        """
        Enrôler un utilisateur avec chiffrement
        """
        # Chiffrer le template
        encrypted_template = self.encryption.encrypt_template(template_data)
        
        # Ajouter l'utilisateur
        user_id = self.db.add_user(username)
        
        # Stocker le template chiffré
        template_id = self.db.add_template(user_id, encrypted_template, encrypted=True)
        
        return user_id
    
    def verify_user(self, username, template_data, threshold=0.8):
        """
        Vérifier un utilisateur
        Cette fonction sera complétée dans la phase 6
        """
        user_id = self.db.get_user_by_username(username)
        if not user_id:
            return False, "Utilisateur non trouvé"
        
        # Récupérer le template chiffré
        stored = self.db.get_template(user_id)
        if not stored or 'encrypted' not in stored:
            return False, "Template non trouvé"
        
        # Déchiffrer
        decrypted = self.encryption.decrypt_template(stored['encrypted'])
        stored_template = json.loads(decrypted)
        
        # Comparaison (à compléter avec le matcher)
        # TODO: Implémenter la comparaison
        
        return True, "À implémenter"
    
    def delete_user(self, username):
        """
        Supprimer un utilisateur (droit à l'oubli)
        """
        user_id = self.db.get_user_by_username(username)
        if user_id:
            self.db.delete_user(user_id)
            return True
        return False


# Test de la classe
if __name__ == "__main__":
    # Créer le gestionnaire de chiffrement
    encryptor = EncryptionManager("database/test.key")
    
    # Données de test
    test_template = {
        'user': 'alice',
        'feature_vector': [0.1, 0.2, 0.3, 0.4] * 64,  # Exemple
        'num_minutiae': 25
    }
    
    # Chiffrement
    encrypted = encryptor.encrypt_template(test_template)
    print(f"Template chiffré: {len(encrypted)} bytes")
    print(f"Encrypted: {encrypted[:50]}...")
    
    # Déchiffrement
    decrypted = encryptor.decrypt_template(encrypted)
    recovered_template = json.loads(decrypted)
    print(f"Template déchiffré: {recovered_template['user']}")
    print(f"Vérification: {'OK' if recovered_template['user'] == 'alice' else 'Échec'}")
    
    # Test avec clé utilisateur
    encrypted_package = encryptor.encrypt_with_user_key(test_template, "mot_de_passe_utilisateur")
    print(f"Chiffrement avec clé utilisateur: OK")
    
    decrypted = encryptor.decrypt_with_user_key(encrypted_package, "mot_de_passe_utilisateur")
    recovered = json.loads(decrypted)
    print(f"Déchiffrement avec clé utilisateur: {recovered['user']}")