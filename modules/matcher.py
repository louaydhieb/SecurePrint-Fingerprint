"""
Module de comparaison et authentification
Phase 6: Matching des templates biométriques
"""

import numpy as np
from scipy.spatial.distance import euclidean, cosine
from sklearn.preprocessing import normalize

class TemplateMatcher:
    """
    Classe pour la comparaison des templates biométriques
    """
    
    def __init__(self):
        self.threshold = 0.7  # Seuil par défaut
    
    def set_threshold(self, threshold):
        """
        Définir le seuil d'acceptation
        """
        self.threshold = threshold
    
    def euclidean_distance(self, template1, template2):
        """
        Distance euclidienne entre deux vecteurs
        """
        v1 = np.array(template1)
        v2 = np.array(template2)
        
        if len(v1) != len(v2):
            # Ajuster les longueurs si nécessaire
            min_len = min(len(v1), len(v2))
            v1 = v1[:min_len]
            v2 = v2[:min_len]
        
        return euclidean(v1, v2)
    
    def cosine_similarity(self, template1, template2):
        """
        Similarité cosinus entre deux vecteurs
        """
        v1 = np.array(template1)
        v2 = np.array(template2)
        
        # Normalisation
        v1_norm = v1 / (np.linalg.norm(v1) + 1e-10)
        v2_norm = v2 / (np.linalg.norm(v2) + 1e-10)
        
        return np.dot(v1_norm, v2_norm)
    
    def weighted_matching(self, template1, template2, weights=None):
        """
        Matching pondéré (si certains éléments sont plus importants)
        """
        v1 = np.array(template1)
        v2 = np.array(template2)
        
        if weights is None:
            weights = np.ones(len(v1))
        
        weighted_diff = weights * (v1 - v2) ** 2
        return np.sqrt(np.sum(weighted_diff))
    
    def match(self, template1, template2, method='euclidean'):
        """
        Comparer deux templates
        Retourne: score et booléen d'acceptation
        """
        # Extraire les feature vectors
        if isinstance(template1, dict):
            t1 = template1.get('feature_vector', template1)
        else:
            t1 = template1
        
        if isinstance(template2, dict):
            t2 = template2.get('feature_vector', template2)
        else:
            t2 = template2
        
        # Calculer le score
        if method == 'euclidean':
            score = self.euclidean_distance(t1, t2)
            # Pour la distance euclidienne, plus le score est bas, mieux c'est
            accepted = score < self.threshold
            return score, accepted
        elif method == 'cosine':
            score = self.cosine_similarity(t1, t2)
            # Pour la similarité cosinus, plus le score est élevé, mieux c'est
            accepted = score > self.threshold
            return score, accepted
        else:
            raise ValueError(f"Méthode inconnue: {method}")
    
    def match_multiple(self, template, candidates):
        """
        Comparer un template avec plusieurs candidats
        """
        results = []
        for candidate_id, candidate_template in candidates:
            score, accepted = self.match(template, candidate_template)
            results.append({
                'id': candidate_id,
                'score': score,
                'accepted': accepted
            })
        
        # Trier par score (meilleur en premier)
        results.sort(key=lambda x: x['score'])
        return results
    
    def compute_far_frr(self, genuine_scores, impostor_scores):
        """
        Calculer les taux de fausse acceptation (FAR) et faux rejet (FRR)
        Pour évaluer les performances du système
        """
        far = []
        frr = []
        thresholds = np.linspace(0, max(genuine_scores + impostor_scores), 100)
        
        for t in thresholds:
            # FAR: impostors acceptés / total impostors
            far.append(sum(1 for s in impostor_scores if s < t) / len(impostor_scores))
            # FRR: genuines rejetés / total genuines
            frr.append(sum(1 for s in genuine_scores if s > t) / len(genuine_scores))
        
        return far, frr, thresholds
    
    def find_eer(self, genuine_scores, impostor_scores):
        """
        Trouver le taux d'erreur égal (EER)
        """
        far, frr, thresholds = self.compute_far_frr(genuine_scores, impostor_scores)
        
        # Trouver le seuil où FAR ≈ FRR
        diff = [abs(f - g) for f, g in zip(far, frr)]
        eer_index = np.argmin(diff)
        
        eer = (far[eer_index] + frr[eer_index]) / 2
        best_threshold = thresholds[eer_index]
        
        return eer, best_threshold


class Authenticator:
    """
    Système complet d'authentification
    """
    
    def __init__(self, db_manager, encryption_manager, template_generator, matcher):
        self.db = db_manager
        self.encryption = encryption_manager
        self.template_gen = template_generator
        self.matcher = matcher
    
    def enroll(self, username, skeleton_image):
        """
        Enrôler un nouvel utilisateur
        """
        # Extraire les minutiae
        from modules.minutiae import MinutiaeExtractor
        extractor = MinutiaeExtractor()
        minutiae = extractor.extract(skeleton_image)
        
        if len(minutiae) < 10:
            return False, "Pas assez de minutiae détectées"
        
        # Générer le template
        template = self.template_gen.generate_template(minutiae, skeleton_image.shape)
        
        # Chiffrer
        encrypted = self.encryption.encrypt_template(template)
        
        # Stocker
        user_id = self.db.add_user(username)
        self.db.add_template(user_id, encrypted, encrypted=True)
        
        return True, f"Utilisateur {username} enrôlé avec succès"
    
    def verify(self, username, skeleton_image):
        """
        Vérifier un utilisateur
        """
        # Extraire les minutiae
        from modules.minutiae import MinutiaeExtractor
        extractor = MinutiaeExtractor()
        minutiae = extractor.extract(skeleton_image)
        
        if len(minutiae) < 5:
            return False, "Pas assez de minutiae détectées"
        
        # Générer le template de test
        test_template = self.template_gen.generate_template(minutiae, skeleton_image.shape)
        
        # Récupérer le template stocké
        user_id = self.db.get_user_by_username(username)
        if not user_id:
            return False, "Utilisateur non trouvé"
        
        stored = self.db.get_template(user_id)
        if not stored or 'encrypted' not in stored:
            return False, "Template non trouvé"
        
        # Déchiffrer
        decrypted = self.encryption.decrypt_template(stored['encrypted'])
        stored_template = self.template_gen.deserialize(decrypted)
        
        # Comparer
        score, accepted = self.matcher.match(test_template, stored_template)
        
        if accepted:
            return True, f"Authentification réussie (score: {score:.4f})"
        else:
            return False, f"Authentification échouée (score: {score:.4f})"
    
    def identify(self, skeleton_image, users_list=None):
        """
        Identifier un utilisateur parmi tous les utilisateurs
        """
        # Extraire les minutiae
        from modules.minutiae import MinutiaeExtractor
        extractor = MinutiaeExtractor()
        minutiae = extractor.extract(skeleton_image)
        
        if len(minutiae) < 5:
            return None, "Pas assez de minutiae"
        
        # Générer le template
        test_template = self.template_gen.generate_template(minutiae, skeleton_image.shape)
        
        # Récupérer tous les utilisateurs
        if users_list is None:
            # TODO: Implémenter la récupération de tous les utilisateurs
            pass
        
        # Comparer avec chaque utilisateur
        best_score = float('inf')
        best_user = None
        
        for user_id, stored_template in users_list:
            score, _ = self.matcher.match(test_template, stored_template)
            if score < best_score and score < self.matcher.threshold:
                best_score = score
                best_user = user_id
        
        if best_user:
            return best_user, f"Identifié comme user {best_user}"
        else:
            return None, "Aucune correspondance"


# Test de la classe
if __name__ == "__main__":
    # Créer des templates de test
    template1 = {'feature_vector': [0.1, 0.2, 0.3, 0.4, 0.5]}
    template2 = {'feature_vector': [0.11, 0.21, 0.31, 0.41, 0.51]}
    template3 = {'feature_vector': [0.9, 0.8, 0.7, 0.6, 0.5]}
    
    matcher = TemplateMatcher()
    
    # Comparaison
    score1, accepted1 = matcher.match(template1, template2)
    score2, accepted2 = matcher.match(template1, template3)
    
    print(f"Template1 vs Template2: score={score1:.4f}, accepted={accepted1}")
    print(f"Template1 vs Template3: score={score2:.4f}, accepted={accepted2}")