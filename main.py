#!/usr/bin/env python3
"""
SecurePrint - Système d'Authentification Biométrique Chiffrée
Point d'entrée principal du projet
Version: 2.0
"""

import sys
import tkinter as tk
from pathlib import Path

# Ajouter le dossier parent au path
sys.path.insert(0, str(Path(__file__).parent))

from ui.main_window import SecurePrintApp


def print_banner():
    """Afficher la bannière du projet"""
    banner = r"""
    ╔═══════════════════════════════════════════════════════════════════════════════╗
    ║                                                                               ║
    ║   ███████╗███████╗ ██████╗██╗   ██╗██████╗ ███████╗██████╗  ██████╗ ███╗   ██╗║
    ║   ██╔════╝██╔════╝██╔════╝██║   ██║██╔══██╗██╔════╝██╔══██╗██╔═══██╗████╗  ██║║
    ║   ███████╗█████╗  ██║     ██║   ██║██████╔╝█████╗  ██████╔╝██║   ██║██╔██╗ ██║║
    ║   ╚════██║██╔══╝  ██║     ██║   ██║██╔══██╗██╔══╝  ██╔══██╗██║   ██║██║╚██╗██║║
    ║   ███████║███████╗╚██████╗╚██████╔╝██║  ██║███████╗██║  ██║╚██████╔╝██║ ╚████║║
    ║   ╚══════╝╚══════╝ ╚═════╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═══╝║
    ║                                                                               ║
    ║                    Authentification Biométrique Chiffrée                       ║
    ║                         Protection des Templates AES-256                       ║
    ║                                                                               ║
    ╚═══════════════════════════════════════════════════════════════════════════════╝
    
    [Privacy by Design] Conformité RGPD | Chiffrement AES-256 | Template Protection
    """
    print(banner)


def main():
    """Fonction principale"""
    print_banner()
    print("\n🖥️  Lancement de l'interface graphique...\n")
    
    try:
        root = tk.Tk()
        app = SecurePrintApp(root)
        root.mainloop()
    except Exception as e:
        print(f"❌ Erreur lors du lancement: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()