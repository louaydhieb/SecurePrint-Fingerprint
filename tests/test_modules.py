"""
Tests unitaires pour les modules de SecurePrint
"""

import unittest
import numpy as np
import cv2
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.preprocessor import FingerprintPreprocessor
from modules.minutiae import MinutiaeExtractor
from modules.template import TemplateGenerator, DatabaseManager
from modules.encryption import EncryptionManager
from modules.matcher import TemplateMatcher


class TestPreprocessor(unittest.TestCase):
    """Tests pour le module de prétraitement"""
    
    def setUp(self):
        self.preprocessor = FingerprintPreprocessor()
        # Créer une image de test
        self.test_image = np.ones((100, 100), dtype=np.uint8) * 200
        self.test_image[20:80, 20:80] = 50
    
    def test_load_image(self):
        """Test de chargement d'image"""
        # TODO: Créer un fichier temporaire pour le test
        pass
    
    def test_enhance_contrast(self):
        """Test d'amélioration du contraste"""
        enhanced = self.preprocessor.enhance_contrast(self.test_image)
        self.assertEqual(enhanced.shape, self.test_image.shape)
    
    def test_binarize(self):
        """Test de binarisation"""
        binary = self.preprocessor.binarize(self.test_image)
        self.assertEqual(binary.shape, self.test_image.shape)
        self.assertTrue(np.all(np.logical_or(binary == 0, binary == 255)))


class TestMinutiaeExtractor(unittest.TestCase):
    """Tests pour l'extraction des minutiae"""
    
    def setUp(self):
        self.extractor = MinutiaeExtractor()
        # Créer un squelette simple pour les tests
        self.skeleton = np.zeros((50, 50), dtype=np.uint8)
        # Ligne verticale
        self.skeleton[10:40, 25] = 1
        # Bifurcation
        self.skeleton[25, 20:30] = 1
    
    def test_compute_crossing_number(self):
        """Test du calcul du Crossing Number"""
        window = np.ones((3, 3), dtype=np.uint8)
        cn = self.extractor.compute_crossing_number(window)
        self.assertEqual(cn, 0)  # Pixels intérieurs donnent CN=0
    
    def test_detect_minutiae(self):
        """Test de détection des minutiae"""
        minutiae = self.extractor.detect_minutiae(self.skeleton)
        # Vérifier qu'on a détecté des points
        self.assertGreater(len(minutiae), 0)


class TestTemplateGenerator(unittest.TestCase):
    """Tests pour la génération de templates"""
    
    def setUp(self):
        self.generator = TemplateGenerator()
        self.test_minutiae = [
            {'x': 10, 'y': 20, 'type': 'ridge_ending', 'angle': 0.5},
            {'x': 30, 'y': 40, 'type': 'bifurcation', 'angle': 1.2},
            {'x': 50, 'y': 60, 'type': 'ridge_ending', 'angle': -0.3},
        ]
    
    def test_normalize_minutiae(self):
        """Test de normalisation"""
        normalized = self.generator.normalize_minutiae(self.test_minutiae, (100, 100))
        self.assertEqual(len(normalized), len(self.test_minutiae))
    
    def test_create_feature_vector(self):
        """Test de création du vecteur de caractéristiques"""
        vector = self.generator.create_feature_vector(self.test_minutiae)
        self.assertGreater(len(vector), 0)
    
    def test_generate_template(self):
        """Test de génération complète du template"""
        template = self.generator.generate_template(self.test_minutiae, (100, 100))
        self.assertIn('feature_vector', template)
        self.assertIn('num_minutiae', template)


class TestEncryptionManager(unittest.TestCase):
    """Tests pour le chiffrement"""
    
    def setUp(self):
        self.encryptor = EncryptionManager("database/test_key.key")
        self.test_data = {
            'user': 'test',
            'vector': [0.1, 0.2, 0.3]
        }
    
    def test_encrypt_decrypt(self):
        """Test de chiffrement/déchiffrement"""
        encrypted = self.encryptor.encrypt_template(self.test_data)
        decrypted = self.encryptor.decrypt_template(encrypted)
        
        import json
        recovered = json.loads(decrypted)
        self.assertEqual(recovered['user'], 'test')
    
    def test_user_key_encryption(self):
        """Test de chiffrement avec clé utilisateur"""
        encrypted = self.encryptor.encrypt_with_user_key(self.test_data, "password")
        self.assertIn('encrypted', encrypted)
        self.assertIn('salt', encrypted)


class TestTemplateMatcher(unittest.TestCase):
    """Tests pour la comparaison de templates"""
    
    def setUp(self):
        self.matcher = TemplateMatcher()
        self.template1 = {'feature_vector': [0.1, 0.2, 0.3, 0.4, 0.5]}
        self.template2 = {'feature_vector': [0.11, 0.21, 0.31, 0.41, 0.51]}
        self.template3 = {'feature_vector': [0.9, 0.8, 0.7, 0.6, 0.5]}
    
    def test_euclidean_distance(self):
        """Test de distance euclidienne"""
        dist1 = self.matcher.euclidean_distance(self.template1['feature_vector'], 
                                                 self.template2['feature_vector'])
        dist2 = self.matcher.euclidean_distance(self.template1['feature_vector'], 
                                                 self.template3['feature_vector'])
        self.assertLess(dist1, dist2)
    
    def test_cosine_similarity(self):
        """Test de similarité cosinus"""
        sim1 = self.matcher.cosine_similarity(self.template1['feature_vector'], 
                                              self.template2['feature_vector'])
        sim2 = self.matcher.cosine_similarity(self.template1['feature_vector'], 
                                              self.template3['feature_vector'])
        self.assertGreater(sim1, sim2)
    
    def test_match(self):
        """Test de la fonction match"""
        score, accepted = self.matcher.match(self.template1, self.template2)
        self.assertIsInstance(score, float)
        self.assertIsInstance(accepted, bool)


def run_all_tests():
    """
    Exécuter tous les tests
    """
    # Créer une suite de tests
    test_suite = unittest.TestSuite()
    
    # Ajouter les tests
    test_suite.addTest(unittest.makeSuite(TestPreprocessor))
    test_suite.addTest(unittest.makeSuite(TestMinutiaeExtractor))
    test_suite.addTest(unittest.makeSuite(TestTemplateGenerator))
    test_suite.addTest(unittest.makeSuite(TestEncryptionManager))
    test_suite.addTest(unittest.makeSuite(TestTemplateMatcher))
    
    # Exécuter
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(test_suite)
    
    # Afficher le résumé
    print("\n" + "="*50)
    print(f"Tests exécutés: {result.testsRun}")
    print(f"Échecs: {len(result.failures)}")
    print(f"Erreurs: {len(result.errors)}")
    
    return result.wasSuccessful()


if __name__ == "__main__":
    run_all_tests()