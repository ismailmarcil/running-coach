import os
from getpass import getpass

from garminconnect import Garmin

TOKENSTORE = os.path.expanduser(os.getenv("GARMINTOKENS", "~/.garminconnect"))

def login()-> Garmin:
    """Se connecte à Garmin Connect et retourne un objet Garmin. 
    Cet objet sera notre client pour interagir avec l'API Garmin Connect."""
    
    #on essaie d'abord les tokens déjà enregostrés

    try : 
        client = Garmin()
        client.login(TOKENSTORE)
        print("Connexion réussie avec les tokens enregistrés.")
        return client
    except Exception as e:
        print(f"Pas de tokens valides ({type(e).__name__}), connexion complète…")

    #si ça ne marche pas, on demande le login, le mdp et le MFA 
    #Puis on sauve les tokens pour la prochaine fois
    email = input("Email Garmin : ")
    password = getpass("Mot de passe Garmin : ")
    client = Garmin(
                email=email,
                password=password,
                prompt_mfa=lambda: input("MFA code: "),
            )
    client.login(TOKENSTORE)
    return client



if __name__ == "__main__":
    client = login()
    print("Connexion réussie : ", client.get_full_name())

   