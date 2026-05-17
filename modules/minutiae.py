"""
Module d'extraction des minutiae - VERSION MAXIMUM
Phase 3: Détection de TOUS les points caractéristiques
"""

import numpy as np
import cv2
from pathlib import Path

class MinutiaeExtractor:
    """
    Classe pour l'extraction des points caractéristiques (minutiae)
    Version optimisée pour détecter le MAXIMUM de points
    """
    
    def __init__(self):
        self.minutiae = []
        self.skeleton = None
        
    def set_skeleton(self, skeleton_image):
        """
        Définir l'image squelettisée
        """
        if skeleton_image.dtype != np.uint8:
            skeleton_image = skeleton_image.astype(np.uint8)
        
        # Normaliser à 0 et 1
        if np.max(skeleton_image) > 1:
            skeleton_image = skeleton_image // 255
        
        self.skeleton = skeleton_image
        
    def compute_crossing_number(self, window):
        """
        Calculer le Crossing Number pour une fenêtre 3x3
        """
        window = (window > 0).astype(int)
        
        neighbors = [
            window[0, 1],   # P1 (nord)
            window[0, 2],   # P2 (nord-est)
            window[1, 2],   # P3 (est)
            window[2, 2],   # P4 (sud-est)
            window[2, 1],   # P5 (sud)
            window[2, 0],   # P6 (sud-ouest)
            window[1, 0],   # P7 (ouest)
            window[0, 0]    # P8 (nord-ouest)
        ]
        
        cn = 0
        for i in range(8):
            cn += abs(neighbors[i] - neighbors[(i+1) % 8])
        
        return cn // 2
    
    def detect_minutiae(self, skeleton):
        """
        Détecter TOUTES les minutiae sur l'image squelettisée
        AUCUN FILTRAGE - tous les points CN=1 et CN=3 sont gardés
        """
        self.set_skeleton(skeleton)
        height, width = self.skeleton.shape
        minutiae_list = []
        
        print(f"   🔍 Parcours de l'image: {width} x {height} pixels")
        
        # Parcourir TOUS les pixels (sauf les bords extrêmes)
        for i in range(1, height - 1):
            for j in range(1, width - 1):
                if self.skeleton[i, j] == 1:
                    window = self.skeleton[i-1:i+2, j-1:j+2]
                    cn = self.compute_crossing_number(window)
                    
                    # GARDER TOUS les points avec CN=1 (terminaisons) ou CN=3 (bifurcations)
                    if cn == 1:
                        minutiae_list.append({
                            'x': int(j),
                            'y': int(i),
                            'type': 'ridge_ending',
                            'cn': int(cn)
                        })
                    elif cn == 3:
                        minutiae_list.append({
                            'x': int(j),
                            'y': int(i),
                            'type': 'bifurcation',
                            'cn': int(cn)
                        })
                    # Note: On garde aussi CN=4+? Non, ce sont des croisements rares
        
        print(f"   📍 Détection brute: {len(minutiae_list)} points trouvés")
        self.minutiae = minutiae_list
        return minutiae_list
    
    def compute_orientation(self, minutiae_points, skeleton):
        """
        Calculer l'angle de chaque minutie
        """
        if skeleton.dtype != np.float32:
            skeleton_float = skeleton.astype(np.float32)
        else:
            skeleton_float = skeleton
        
        for minutia in minutiae_points:
            x, y = minutia['x'], minutia['y']
            
            region_size = 15
            x_min = max(0, x - region_size)
            x_max = min(skeleton.shape[1], x + region_size)
            y_min = max(0, y - region_size)
            y_max = min(skeleton.shape[0], y + region_size)
            
            region = skeleton_float[y_min:y_max, x_min:x_max]
            
            if region.size == 0:
                minutia['angle'] = 0.0
                continue
            
            gx = cv2.Sobel(region, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(region, cv2.CV_32F, 0, 1, ksize=3)
            
            angle = np.arctan2(np.sum(gy), np.sum(gx))
            minutia['angle'] = float(angle)
            
        return minutiae_points
    
    def filter_minutiae_light(self, minutiae, min_distance=4):
        """
        FILTRAGE TRÈS LÉGER - seulement pour éviter les doublons trop proches
        Distance minimale réduite à 4 pixels pour garder un MAXIMUM de points
        """
        if not minutiae:
            return []
        
        # Garder tous les points, juste éliminer les superpositions extrêmes
        filtered = []
        
        for m in minutiae:
            too_close = False
            for f in filtered:
                distance = np.sqrt((m['x'] - f['x'])**2 + (m['y'] - f['y'])**2)
                if distance < min_distance:
                    too_close = True
                    break
            
            if not too_close:
                filtered.append(m)
        
        print(f"   🎯 Après filtrage léger (dist<{min_distance}): {len(filtered)} points")
        return filtered
    
    def remove_border_minutiae(self, minutiae, border_size=5, image_shape=None):
        """
        Supprimer uniquement les minutiae TRÈS proches des bords (artéfacts)
        border_size réduit à 5 pixels pour garder un MAXIMUM
        """
        if not minutiae or image_shape is None:
            return minutiae
        
        height, width = image_shape[:2]
        filtered = []
        
        for m in minutiae:
            x, y = m['x'], m['y']
            if (x > border_size and x < width - border_size and
                y > border_size and y < height - border_size):
                filtered.append(m)
        
        removed = len(minutiae) - len(filtered)
        if removed > 0:
            print(f"   🧹 Suppression bordure: {removed} points supprimés (bordure {border_size}px)")
        
        return filtered
    
    def extract(self, skeleton_image, filter_distance=4, compute_orientation=True, 
                remove_border=True, border_size=5):
        """
        Pipeline d'extraction - VERSION MAXIMUM
        
        Paramètres optimisés pour garder le PLUS de points possible:
        - filter_distance: 4 pixels (au lieu de 10)
        - border_size: 5 pixels (au lieu de 10)
        """
        print(f"\n   ⚙️ PARAMÈTRES MAXIMUM:")
        print(f"      - Distance minimale: {filter_distance} px")
        print(f"      - Suppression bordure: {border_size} px")
        print(f"      - Calcul orientation: {compute_orientation}")
        
        # Détection de TOUS les points
        minutiae = self.detect_minutiae(skeleton_image)
        
        # Suppression légère des bords
        if remove_border:
            minutiae = self.remove_border_minutiae(minutiae, border_size, skeleton_image.shape)
        
        # Filtrage TRÈS léger (seulement les points trop proches)
        minutiae = self.filter_minutiae_light(minutiae, filter_distance)
        
        # Calcul des orientations
        if compute_orientation and minutiae:
            minutiae = self.compute_orientation(minutiae, skeleton_image)
        
        return minutiae
    
    def visualize(self, image, minutiae, show_orientation=False, show_ids=False):
        """
        Visualiser TOUTES les minutiae sur l'image
        """
        if len(image.shape) == 2:
            vis = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        else:
            vis = image.copy()
        
        for i, m in enumerate(minutiae):
            x, y = m['x'], m['y']
            
            if m['type'] == 'ridge_ending':
                color = (0, 0, 255)  # Rouge
                radius = 2
            else:
                color = (255, 0, 0)  # Bleu
                radius = 3
            
            cv2.circle(vis, (x, y), radius, color, -1)
            
            if show_orientation and 'angle' in m:
                angle = m['angle']
                length = 8
                end_x = int(x + length * np.cos(angle))
                end_y = int(y + length * np.sin(angle))
                cv2.arrowedLine(vis, (x, y), (end_x, end_y), (0, 255, 0), 1)
            
            if show_ids:
                cv2.putText(vis, str(i), (x+3, y-3), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        
        return vis
    
    def get_statistics(self, minutiae):
        """Statistiques détaillées"""
        if not minutiae:
            return {'total': 0, 'terminaisons': 0, 'bifurcations': 0}
        
        return {
            'total': len(minutiae),
            'terminaisons': sum(1 for m in minutiae if m['type'] == 'ridge_ending'),
            'bifurcations': sum(1 for m in minutiae if m['type'] == 'bifurcation')
        }


# Test de la classe - VERSION MAXIMUM
if __name__ == "__main__":
    print("=" * 50)
    print("🔍 EXTRACTION MAXIMUM DE MINUTIAE")
    print("=" * 50)
    
    extractor = MinutiaeExtractor()
    
    # Charger l'image squelettisée
    skeleton_path = Path("data/processed/skeleton.png")
    
    if not skeleton_path.exists():
        print("❌ Image squelettisée non trouvée!")
        print("   Exécutez d'abord le prétraitement.")
        exit(1)
    
    skeleton = cv2.imread(str(skeleton_path), cv2.IMREAD_GRAYSCALE)
    
    if skeleton is not None:
        # Extraire TOUTES les minutiae
        minutiae = extractor.extract(
            skeleton, 
            filter_distance=4,      # MINIMUM pour garder tous les points
            remove_border=True,     # Supprime seulement les artéfacts extrêmes
            border_size=5           # Bordure très petite
        )
        
        # Statistiques
        stats = extractor.get_statistics(minutiae)
        
        print("\n" + "=" * 50)
        print("📊 RÉSULTAT FINAL")
        print("=" * 50)
        print(f"   🔴 Terminaisons : {stats['terminaisons']}")
        print(f"   🔵 Bifurcations : {stats['bifurcations']}")
        print(f"   ⭐ TOTAL        : {stats['total']} minutiae")
        
        # Évaluation
        print("\n📈 ÉVALUATION:")
        if stats['total'] >= 50:
            print("   🎉 EXCELLENT! Très bon nombre de minutiae!")
        elif stats['total'] >= 35:
            print("   ✅ TRÈS BIEN! Nombre de minutiae satisfaisant")
        elif stats['total'] >= 20:
            print("   ⚠️ ACCEPTABLE mais pourrait être amélioré")
        else:
            print("   ❌ INSUFFISANT! Vérifiez la qualité de l'image")
        
        # Sauvegarder visualisation
        output_path = Path("data/processed/minutiae_all.png")
        output_path.parent.mkdir(exist_ok=True)
        
        vis = extractor.visualize(skeleton, minutiae, show_orientation=False, show_ids=False)
        cv2.imwrite(str(output_path), vis)
        
        print(f"\n💾 Visualisation sauvegardée: {output_path}")
        
    else:
        print("❌ Impossible de charger l'image squelettisée")