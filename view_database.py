import sqlite3
from pathlib import Path

def view_database():
    db_path = Path("database/secureprint.db")
    
    if not db_path.exists():
        print("❌ Base de données non trouvée")
        return
    
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    
    print("=" * 50)
    print("🔍 BASE DE DONNÉES SECUREPRINT")
    print("=" * 50)
    
    # Afficher les utilisateurs
    print("\n📋 TABLE USERS:")
    print("-" * 40)
    cursor.execute("SELECT id, username, created_at FROM users")
    users = cursor.fetchall()
    
    if users:
        for user in users:
            print(f"   ID: {user[0]} | Nom: {user[1]} | Créé le: {user[2]}")
    else:
        print("   Aucun utilisateur")
    
    # Afficher les templates
    print("\n🔐 TABLE TEMPLATES:")
    print("-" * 40)
    cursor.execute("SELECT id, user_id, LENGTH(template_encrypted), created_at FROM templates")
    templates = cursor.fetchall()
    
    if templates:
        for tpl in templates:
            taille = tpl[2] if tpl[2] else 0
            print(f"   ID: {tpl[0]} | User ID: {tpl[1]} | Taille chiffrée: {taille} bytes | Créé le: {tpl[3]}")
    else:
        print("   Aucun template")
    
    # Statistiques
    print("\n📊 STATISTIQUES:")
    print("-" * 40)
    cursor.execute("SELECT COUNT(*) FROM users")
    nb_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM templates")
    nb_templates = cursor.fetchone()[0]
    
    print(f"   👥 Utilisateurs: {nb_users}")
    print(f"   🔐 Templates: {nb_templates}")
    
    conn.close()
    print("\n" + "=" * 50)

# Correction ici : il faut == au lieu de juste __name__
if __name__ == "__main__":
    view_database()