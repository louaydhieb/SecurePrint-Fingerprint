"""
Module de prétraitement des images d'empreintes
Phase 2: Binarisation, normalisation et squelettisation
"""

import cv2
import numpy as np
from pathlib import Path

class FingerprintPreprocessor:
    """
    Classe pour le prétraitement des images d'empreintes digitales
    """
    
    def __init__(self):
        self.processed_image = None
        
    def load_image(self, image_path):
        """
        Charger une image depuis un fichier
        """
        if isinstance(image_path, str) or isinstance(image_path, Path):
            # Charger en niveaux de gris
            image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                raise ValueError(f"Impossible de charger l'image: {image_path}")
            return image
        else:
            # Si c'est déjà un array numpy
            return image_path
    
    def enhance_contrast(self, image):
        """
        Améliorer le contraste de l'image
        Utilise l'égalisation d'histogramme adaptative
        """
        # CLAHE (Contrast Limited Adaptive Histogram Equalization)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(image)
        return enhanced
    
    def binarize(self, image, method='otsu'):
        """
        Binariser l'image (convertir en noir et blanc)
        """
        if method == 'otsu':
            # Seuillage d'Otsu automatique
            _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        elif method == 'adaptive':
            # Seuillage adaptatif (meilleur pour éclairage variable)
            binary = cv2.adaptiveThreshold(
                image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY, 11, 2
            )
        else:
            # Seuillage simple
            _, binary = cv2.threshold(image, 127, 255, cv2.THRESH_BINARY)
        
        return binary
    
    def skeletonize_custom(self, binary_image):
        """
        Squelettisation avec l'algorithme de Zhang-Suen (implémentation manuelle)
        Réduit les crêtes à une épaisseur de 1 pixel
        """
        # Convertir en binaire (0 ou 1)
        img = (binary_image > 0).astype(np.uint8)
        skeleton = img.copy()
        
        # Algorithme de Zhang-Suen
        changing = True
        while changing:
            changing = False
            
            # Première sous-itération
            markers = np.zeros_like(img, dtype=bool)
            for i in range(1, img.shape[0] - 1):
                for j in range(1, img.shape[1] - 1):
                    if skeleton[i, j] == 1:
                        # Extraire les voisins (ordre standard de Zhang-Suen)
                        p2 = skeleton[i-1, j]
                        p3 = skeleton[i-1, j+1]
                        p4 = skeleton[i, j+1]
                        p5 = skeleton[i+1, j+1]
                        p6 = skeleton[i+1, j]
                        p7 = skeleton[i+1, j-1]
                        p8 = skeleton[i, j-1]
                        p9 = skeleton[i-1, j-1]
                        
                        # Compter les transitions 0->1
                        neighbors = [p2, p3, p4, p5, p6, p7, p8, p9]
                        transitions = 0
                        for k in range(8):
                            if neighbors[k] == 0 and neighbors[(k+1) % 8] == 1:
                                transitions += 1
                        
                        # Compter les voisins non nuls
                        neighbors_count = sum(neighbors)
                        
                        # Conditions de suppression (première sous-itération)
                        if 2 <= neighbors_count <= 6 and transitions == 1:
                            if p2 * p4 * p6 == 0 and p4 * p6 * p8 == 0:
                                markers[i, j] = True
            
            # Appliquer les marqueurs
            skeleton[markers] = 0
            if np.any(markers):
                changing = True
            
            # Deuxième sous-itération
            markers.fill(False)
            for i in range(1, img.shape[0] - 1):
                for j in range(1, img.shape[1] - 1):
                    if skeleton[i, j] == 1:
                        # Extraire les voisins
                        p2 = skeleton[i-1, j]
                        p3 = skeleton[i-1, j+1]
                        p4 = skeleton[i, j+1]
                        p5 = skeleton[i+1, j+1]
                        p6 = skeleton[i+1, j]
                        p7 = skeleton[i+1, j-1]
                        p8 = skeleton[i, j-1]
                        p9 = skeleton[i-1, j-1]
                        
                        # Compter les transitions
                        neighbors = [p2, p3, p4, p5, p6, p7, p8, p9]
                        transitions = 0
                        for k in range(8):
                            if neighbors[k] == 0 and neighbors[(k+1) % 8] == 1:
                                transitions += 1
                        
                        # Compter les voisins non nuls
                        neighbors_count = sum(neighbors)
                        
                        # Conditions de suppression (deuxième sous-itération)
                        if 2 <= neighbors_count <= 6 and transitions == 1:
                            if p2 * p4 * p8 == 0 and p2 * p6 * p8 == 0:
                                markers[i, j] = True
            
            # Appliquer les marqueurs
            skeleton[markers] = 0
            if np.any(markers):
                changing = True
        
        return skeleton * 255
    
    def skeletonize(self, binary_image):
        """
        Squelettisation de l'image binaire
        Réduit les crêtes à une épaisseur de 1 pixel
        Version robuste qui fonctionne sans ximgproc
        """
        # Inverser si nécessaire (crêtes en blanc sur fond noir)
        if np.mean(binary_image) > 127:
            binary_image = cv2.bitwise_not(binary_image)
        
        # Essayer d'utiliser ximgproc si disponible (plus rapide)
        try:
            if hasattr(cv2, 'ximgproc'):
                skeleton = cv2.ximgproc.thinning(binary_image, thinningType=cv2.ximgproc.THINNING_ZHANGSUEN)
                return skeleton
            else:
                raise AttributeError("ximgproc non disponible")
        except (AttributeError, ImportError):
            # Fallback vers l'implémentation manuelle
            print("   Utilisation de l'algorithme de squelettisation manuel...")
            skeleton = self.skeletonize_custom(binary_image)
            return skeleton
    
    def remove_noise(self, image):
        """
        Supprimer le bruit de l'image
        """
        # Filtre médian pour réduire le bruit
        denoised = cv2.medianBlur(image, 3)
        
        # Ouverture morphologique pour supprimer les petits objets
        kernel = np.ones((2, 2), np.uint8)
        denoised = cv2.morphologyEx(denoised, cv2.MORPH_OPEN, kernel)
        
        return denoised
    
    def process(self, image_path):
        """
        Pipeline complet de prétraitement
        """
        # Chargement
        image = self.load_image(image_path)
        
        # Amélioration du contraste
        enhanced = self.enhance_contrast(image)
        
        # Suppression du bruit
        denoised = self.remove_noise(enhanced)
        
        # Binarisation
        binary = self.binarize(denoised)
        
        # Squelettisation
        skeleton = self.skeletonize(binary)
        
        self.processed_image = skeleton
        
        return {
            'original': image,
            'enhanced': enhanced,
            'binary': binary,
            'skeleton': skeleton
        }
    
    def save_result(self, result, output_path):
        """
        Sauvegarder le résultat du prétraitement
        """
        cv2.imwrite(str(output_path), result['skeleton'])
        
    def display_image(self, image, title="Image"):
        """
        Afficher une image (utile pour le débogage)
        """
        cv2.imshow(title, image)
        cv2.waitKey(0)
        cv2.destroyAllWindows()


# Test de la classe
if __name__ == "__main__":
    preprocessor = FingerprintPreprocessor()
    
    # À remplacer par le chemin de votre image
    test_image = "data/raw/Real/1__M_Left_index_finger.BMP"
    
    try:
        result = preprocessor.process(test_image)
        print("✅ Prétraitement réussi !")
        print(f"   Dimensions de l'image: {result['skeleton'].shape}")
        
        # Sauvegarder le résultat
        from pathlib import Path
        Path("data/processed").mkdir(exist_ok=True)
        preprocessor.save_result(result, "data/processed/skeleton.png")
        print("   Squelette sauvegardé: data/processed/skeleton.png")
        
    except Exception as e:
        print(f"❌ Erreur: {e}")