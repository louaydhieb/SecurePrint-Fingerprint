import sqlite3
import threading
import json
import numpy as np
from pathlib import Path
from datetime import datetime

class TemplateGenerator:
    """
    Classe pour la génération de templates à partir des minutiae
    """
    
    def __init__(self):
        self.template = None
        
    def normalize_minutiae(self, minutiae, image_shape):
        """Normaliser les positions des minutiae"""
        if not minutiae:
            return []
        
        # Extraire les coordonnées
        points = np.array([[m['x'], m['y']] for m in minutiae])
        
        # Calculer le centre de masse
        center = np.mean(points, axis=0)
        
        # Centrer les points
        centered = points - center
        
        # Calculer l'orientation principale
        angles = [m.get('angle', 0) for m in minutiae]
        if angles:
            mean_angle = np.arctan2(np.mean(np.sin(angles)), np.mean(np.cos(angles)))
        else:
            mean_angle = 0
        
        # Rotation pour aligner
        rotation_matrix = np.array([
            [np.cos(-mean_angle), -np.sin(-mean_angle)],
            [np.sin(-mean_angle), np.cos(-mean_angle)]
        ])
        rotated = np.dot(centered, rotation_matrix.T)
        
        # Mise à l'échelle
        scale = np.max(np.abs(rotated)) + 1e-6
        scaled = rotated / scale
        
        # Reconstruction des minutiae normalisées
        normalized_minutiae = []
        for i, m in enumerate(minutiae):
            normalized_minutiae.append({
                'x': float(scaled[i, 0]),
                'y': float(scaled[i, 1]),
                'type': m['type'],
                'angle': float(m.get('angle', 0) - mean_angle)
            })
        
        return normalized_minutiae
    
    def create_feature_vector(self, minutiae, max_points=50):
        """Créer un vecteur de caractéristiques"""
        if not minutiae:
            return np.array([])
        
        # Limiter le nombre de points
        if len(minutiae) > max_points:
            minutiae = sorted(minutiae, key=lambda m: abs(m['angle']), reverse=True)
            minutiae = minutiae[:max_points]
        
        # Créer des paires de minutiae
        n = len(minutiae)
        feature_vector = []
        
        for i in range(min(n, 30)):
            for j in range(i + 1, min(n, 30)):
                dx = minutiae[i]['x'] - minutiae[j]['x']
                dy = minutiae[i]['y'] - minutiae[j]['y']
                distance = np.sqrt(dx**2 + dy**2)
                
                angle_diff = np.sin(minutiae[i]['angle'] - minutiae[j]['angle'])
                
                feature_vector.extend([distance, angle_diff])
        
        # Padding si nécessaire
        target_length = 256
        if len(feature_vector) < target_length:
            feature_vector.extend([0] * (target_length - len(feature_vector)))
        else:
            feature_vector = feature_vector[:target_length]
        
        return np.array(feature_vector)
    
    def generate_template(self, minutiae, image_shape):
        """Générer un template complet"""
        normalized = self.normalize_minutiae(minutiae, image_shape)
        feature_vector = self.create_feature_vector(normalized)
        
        self.template = {
            'feature_vector': feature_vector.tolist(),
            'num_minutiae': len(minutiae),
            'normalized_minutiae': normalized,
            'created_at': datetime.now().isoformat()
        }
        
        return self.template
    
    def serialize(self, template):
        """Sérialiser le template en JSON"""
        return json.dumps(template)
    
    def deserialize(self, json_string):
        """Désérialiser le template depuis JSON"""
        template = json.loads(json_string)
        if 'feature_vector' in template:
            template['feature_vector'] = np.array(template['feature_vector'])
        return template


class DatabaseManager:
    """
    Gestionnaire de base de données SQLite thread-safe
    """
    
    def __init__(self, db_path="database/secureprint.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(exist_ok=True)
        self.local = threading.local()  # Stockage thread-local
        self._lock = threading.Lock()   # Verrou pour les opérations critiques
        self._init_database()
    
    def _get_connection(self):
        """Obtenir une connexion thread-local"""
        if not hasattr(self.local, 'conn') or self.local.conn is None:
            self.local.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self.local.conn.row_factory = sqlite3.Row
        return self.local.conn
    
    def _get_cursor(self):
        """Obtenir un curseur thread-local"""
        conn = self._get_connection()
        return conn.cursor()
    
    def _init_database(self):
        """Initialiser la base de données (thread-safe)"""
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            cursor = conn.cursor()
            
            # Table des utilisateurs
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Table des templates
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    template_data TEXT,
                    template_encrypted BLOB,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (id)
                )
            ''')
            
            conn.commit()
            conn.close()
    
    def add_user(self, username):
        """Ajouter un utilisateur (thread-safe)"""
        with self._lock:
            conn = self._get_connection()
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "INSERT INTO users (username) VALUES (?)",
                    (username,)
                )
                conn.commit()
                return cursor.lastrowid
            except sqlite3.IntegrityError:
                # L'utilisateur existe déjà
                cursor.execute(
                    "SELECT id FROM users WHERE username = ?",
                    (username,)
                )
                result = cursor.fetchone()
                return result[0] if result else None
    
    def add_template(self, user_id, template_data, encrypted=False):
        """Ajouter un template (thread-safe)"""
        with self._lock:
            conn = self._get_connection()
            cursor = conn.cursor()
            
            if encrypted:
                cursor.execute(
                    "INSERT INTO templates (user_id, template_encrypted) VALUES (?, ?)",
                    (user_id, template_data)
                )
            else:
                cursor.execute(
                    "INSERT INTO templates (user_id, template_data) VALUES (?, ?)",
                    (user_id, template_data)
                )
            
            conn.commit()
            return cursor.lastrowid
    
    def get_template(self, user_id):
        """Récupérer le template d'un utilisateur (thread-safe)"""
        with self._lock:
            cursor = self._get_cursor()
            cursor.execute(
                "SELECT template_data, template_encrypted FROM templates WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                (user_id,)
            )
            result = cursor.fetchone()
            
            if result:
                template_data = result['template_data']
                template_encrypted = result['template_encrypted']
                if template_encrypted:
                    return {'encrypted': template_encrypted}
                elif template_data:
                    return {'data': template_data}
            return None
    
    def get_user_by_username(self, username):
        """Récupérer un utilisateur par son nom (thread-safe)"""
        with self._lock:
            cursor = self._get_cursor()
            cursor.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,)
            )
            result = cursor.fetchone()
            return result['id'] if result else None
    
    def get_all_users(self):
        """Récupérer tous les utilisateurs (thread-safe)"""
        with self._lock:
            cursor = self._get_cursor()
            cursor.execute("SELECT id, username, created_at FROM users ORDER BY created_at DESC")
            results = cursor.fetchall()
            return [{'id': r['id'], 'username': r['username'], 'created_at': r['created_at']} for r in results]
    
    def delete_user(self, user_id):
        """Supprimer un utilisateur (droit à l'oubli) (thread-safe)"""
        with self._lock:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM templates WHERE user_id = ?", (user_id,))
            cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
            return True
    
    def delete_user_by_username(self, username):
        """Supprimer un utilisateur par son nom (thread-safe)"""
        user_id = self.get_user_by_username(username)
        if user_id:
            return self.delete_user(user_id)
        return False
    
    def close(self):
        """Fermer la connexion thread-local"""
        if hasattr(self.local, 'conn') and self.local.conn:
            self.local.conn.close()
            self.local.conn = None


# Test de la classe
if __name__ == "__main__":
    print("=== Test de DatabaseManager ===")
    
    # Test avec thread
    import threading
    import time
    
    db = DatabaseManager("database/test.db")
    
    def test_add_user(name):
        user_id = db.add_user(name)
        print(f"[Thread {threading.current_thread().name}] Ajouté: {name} -> ID {user_id}")
        return user_id
    
    # Créer plusieurs threads
    threads = []
    for i in range(5):
        t = threading.Thread(target=test_add_user, args=(f"user_{i}",), name=f"Thread-{i}")
        threads.append(t)
        t.start()
    
    for t in threads:
        t.join()
    
    # Afficher tous les utilisateurs
    users = db.get_all_users()
    print(f"\nTous les utilisateurs: {users}")
    
    db.close()
    print("Test terminé!")