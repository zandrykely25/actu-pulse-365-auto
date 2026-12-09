import os
import json
import random
import hashlib
import re
from io import BytesIO
from urllib.parse import quote
import requests
import feedparser
from PIL import Image, ImageDraw, ImageFont

FICHIER_MEMOIRE = "actus_vues.json"
FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()
FB_ACCESS_TOKEN = os.environ.get("FB_ACCESS_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
OMDB_API_KEY = os.environ.get("OMDB_API_KEY", "").strip()

def u(*parts):
    return "".join(parts)

H_USGS = u("https://", "earthquake.usgs.gov", "/earthquakes/feed/v1.0/summary/significant_day.geojson")

SOURCES = [
    {"cat": "CYBER & TECH", "hashtag": "#TheHackerNews", "url": u("https://", "https://feedburner.com", "/TheHackersNews"), "couleur": (0, 195, 255)},
    {"cat": "CYBER & TECH", "hashtag": "#BleepingComputer", "url": u("https://", "https://bleepingcomputer.com", "/feed/"), "couleur": (0, 195, 255)},
    {"cat": "TECH & CHINE IT", "hashtag": "#SCMPTech", "url": u("https://", "https://scmp.com", "/rss/36/feed"), "couleur": (0, 210, 170)},
    {"cat": "TECH & IA", "hashtag": "#Frandroid", "url": u("https://", "https://frandroid.com", "/feed"), "couleur": (0, 195, 255)},
    {"cat": "ELON MUSK & ESPACE", "hashtag": "#SpaceNews", "url": u("https://", "spacenews.com", "/feed/"), "couleur": (180, 130, 255)},
    {"cat": "ELON MUSK & ESPACE", "hashtag": "#Teslarati", "url": u("https://", "https://teslarati.com", "/feed/"), "couleur": (180, 130, 255)},
    {"cat": "CINÉ & MARVEL", "hashtag": "#Variety", "url": u("https://", "variety.com", "/feed/"), "couleur": (255, 185, 0)},
    {"cat": "CINÉ & BOX-OFFICE", "hashtag": "#Deadline", "url": u("https://", "deadline.com", "/feed/"), "couleur": (255, 185, 0)},
    {"cat": "ACTU MONDE", "hashtag": "#France24", "url": u("https://", "https://france24.com", "/fr/rss"), "couleur": (255, 75, 95)},
    {"cat": "ACTU MONDE", "hashtag": "#RFI", "url": u("https://", "www.rfi.fr", "/fr/rss"), "couleur": (255, 75, 95)},
]

def convertir_gras_unicode(texte):
    """Transforme les lettres normales en Gras Sans-Serif (style Avant Garde / Nutella) pour Facebook."""
    normal = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    gras   = "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵"
    table = str.maketrans(normal, gras)
    return texte.translate(table)

def formater_legende_facebook(texte_corps, hashtag_source, note_rt=""):
    """Met tout le texte en gras SAUF les lignes contenant des hashtags."""
    lignes_finales = []
    for ligne in texte_corps.splitlines():
        if "#" in ligne:
            lignes_finales.append(ligne)
        else:
            lignes_finales.append(convertir_gras_unicode(ligne))
    resultat = "\n".join(lignes_finales).strip()
    if note_rt:
        resultat += f"\n\n{convertir_gras_unicode(note_rt)}"
    resultat += f"\n\nSource : {hashtag_source} #ActuPulse365"
    return resultat

def charger_memoire():
    if os.path.exists(FICHIER_MEMOIRE):
        try:
            with open(FICHIER_MEMOIRE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []

def sauvegarder_memoire(liste_ids):
    with open(FICHIER_MEMOIRE, "w", encoding="utf-8") as f:
        json.dump(liste_ids[-500:], f, ensure_ascii=False, indent=2)

def generer_id(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]
def verifier_seismes_usgs(vus):
    url = "https://usgs.gov"
    try:
        r = requests.get(url, timeout=15)
        data = r.json()
        for feat in data.get("features", []):
            props = feat.get("properties", {})
            mag = props.get("mag", 0)
            place = props.get("place", "Zone inconnue")
            tsunami = props.get("tsunami", 0)
            eq_id = "usgs_" + str(feat.get("id"))
            if mag >= 6.0 and eq_id not in vus:
                alerte_tsu = " | ALERTE TSUNAMI ÉMISE" if tsunami == 1 else ""
                return {
                    "id": eq_id,
                    "cat": "ALERTE SÉISME",
                    "couleur": (255, 45, 45),
                    "hashtag": "#USGS",
                    "titre_brut": f"Séisme majeur de magnitude {mag} détecté près de {place}{alerte_tsu}",
                    "resume_brut": f"L'institut géologique américain USGS rapporte un puissant tremblement de terre de magnitude {mag} localisé à {place}.{alerte_tsu}",
                    "priorite": 1
                }
    except Exception as e:
        print(f"Erreur USGS : {e}")
    return None

def collecter_candidats(vus):
    candidats = []
    seisme = verifier_seismes_usgs(vus)
    if seisme:
        candidats.append(seisme)

    sources_melangees = SOURCES[:]
    random.shuffle(sources_melangees)

    for src in sources_melangees:
        try:
            feed = feedparser.parse(src["url"])
            for entry in feed.entries[:4]:
                titre = entry.get("title", "").strip()
                resume = re.sub(r"<[^>]+>", "", entry.get("summary", entry.get("description", ""))).strip()
                uid = generer_id(titre)
                if titre and uid not in vus:
                    candidats.append({
                        "id": uid,
                        "cat": src["cat"],
                        "couleur": src["couleur"],
                        "hashtag": src["hashtag"],
                        "titre_brut": titre,
                        "resume_brut": resume[:600],
                        "priorite": 2
                    })
        except Exception as e:
            print(f"Erreur RSS {src['hashtag']} : {e}")
    return candidats

def chercher_rotten_tomatoes(titre_film):
    if not OMDB_API_KEY or not titre_film:
        return ""
    try:
        url = f"http://omdbapi.com{quote(titre_film)}&apikey={OMDB_API_KEY}"
        r = requests.get(url, timeout=10).json()
        if r.get("Response") == "True":
            for rating in r.get("Ratings", []):
                if rating.get("Source") == "Rotten Tomatoes":
                    return f"🍅 Score Rotten Tomatoes ({r.get('Title')}) : {rating.get('Value')}"
    except Exception:
        pass
    return ""

def traiter_avec_gemini(actu):
    if not GEMINI_API_KEY:
        return {
            "titre_affiche": actu["titre_brut"][:80].upper(),
            "texte_corps": f"📡 {actu['titre_brut']}\n\n{actu['resume_brut'][:300]}...\n\nQu'en pensez-vous ? 👇",
            "prompt_image": f"Dramatic news illustration about {actu['cat']}, futuristic digital style, ultra detailed 8k, no text, no logos",
            "titre_film": ""
        }

    prompt = f"""
Tu es le rédacteur en chef du média francophone 'Actu Pulse 365'.
Réécris intégralement cette actualité en français de façon engageante, claire et 100% originale (aucune phrase copiée).
Catégorie : {actu['cat']}
Titre original : {actu['titre_brut']}
Détails : {actu['resume_brut']}

Réponds UNIQUEMENT au format JSON strict avec ces 4 clés :
{{
  "titre_affiche": "Titre très court et percutant en MAJUSCULES (maximum 75 caractères) pour l'affiche image",
  "texte_corps": "Post Facebook viral en français avec emojis, 3 paragraphes courts et une question finale pour engager les abonnés (SANS aucun lien URL et SANS hashtags)",
  "prompt_image": "Prompt détaillé en anglais pour générer une illustration dramatique, cinématographique et ultra HD 8k liée à l'événement (SANS texte, SANS logo de marque, SANS visage réaliste de personnalité politique)",
  "titre_film": "Si l'actualité porte sur un film ou une série précise (Marvel, Netflix, box-office), indique son titre exact en anglais ici, sinon chaîne vide"
}}
"""
    url = f"https://googleapis.com{GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }
    try:
        r = requests.post(url, json=payload, timeout=30)
        res = r.json()
        texte_json = res["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(texte_json)
    except Exception as e:
        print(f"Erreur Gemini : {e}")
        return None
def charger_police(taille, gras=True):
    """Télécharge et utilise Poppins ExtraBold (style géométrique Avant Garde / Nutella) pour les affiches."""
    chemin_poppins = "/tmp/Poppins-ExtraBold.ttf" if gras else "/tmp/Poppins-Medium.ttf"
    url_poppins = (
        "https://github.com"
        if gras else
        "https://github.com"
    )
    if not os.path.exists(chemin_poppins):
        try:
            r = requests.get(url_poppins, timeout=15)
            if r.status_code == 200:
                with open(chemin_poppins, "wb") as f:
                    f.write(r.content)
        except Exception:
            pass
    if os.path.exists(chemin_poppins):
        return ImageFont.truetype(chemin_poppins, taille)

    fallback = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    return ImageFont.truetype(fallback, taille) if os.path.exists(fallback) else ImageFont.load_default()

def decouper_texte(draw, texte, police, largeur_max):
    mots = texte.split()
    lignes, ligne_courante = [], ""
    for mot in mots:
        test = f"{ligne_courante} {mot}".strip()
        bbox = draw.textbbox((0, 0), test, font=police)
        if bbox[2] - bbox[0] <= largeur_max:
            ligne_courante = test
        else:
            if ligne_courante:
                lignes.append(ligne_courante)
            ligne_courante = mot
    if ligne_courante:
        lignes.append(ligne_courante)
    return lignes[:4]

def generer_affiche_hd(cat, couleur_cat, titre_affiche, prompt_image, hashtag_source):
    W, H = 1080, 1350
    seed = random.randint(1, 999999)
    url_img = f"https://pollinations.ai{quote(prompt_image)}?width=1080&height=1350&seed={seed}&nologo=true&enhance=true"

    fond = None
    try:
        resp = requests.get(url_img, timeout=45)
        if resp.status_code == 200:
            fond = Image.open(BytesIO(resp.content)).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    except Exception as e:
        print(f"Fallback fond graphique : {e}")

    if fond is None:
        fond = Image.new("RGB", (W, H), (14, 20, 38))

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    for y in range(450, H):
        alpha = int(min(245, ((y - 450) / (H - 450)) ** 1.3 * 255))
        draw_ov.rectangle([(0, y), (W, y + 1)], fill=(10, 14, 26, alpha))

    draw_ov.rectangle([(0, 0), (W, 130)], fill=(10, 14, 26, 170))
    canvas = Image.alpha_composite(fond.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(canvas)

    police_logo = charger_police(36, gras=True)
    draw.text((50, 42), "ACTU PULSE", fill=(255, 255, 255, 255), font=police_logo)
    draw.text((295, 42), "365", fill=(0, 210, 255, 255), font=police_logo)

    police_badge = charger_police(26, gras=True)
    bbox_cat = draw.textbbox((0, 0), cat, font=police_badge)
    w_cat = bbox_cat[2] - bbox_cat[0] + 44
    x_badge = W - w_cat - 50
    draw.rounded_rectangle([(x_badge, 38), (W - 50, 92)], radius=12, fill=couleur_cat + (240,))
    draw.text((x_badge + 22, 48), cat, fill=(10, 14, 26, 255), font=police_badge)

    police_titre = charger_police(54, gras=True)
    lignes = decouper_texte(draw, titre_affiche, police_titre, W - 130)
    y_depart = H - 155 - (len(lignes) * 70)
    draw.rectangle([(50, y_depart), (64, y_depart + len(lignes) * 70 - 10)], fill=couleur_cat + (255,))

    for i, ligne in enumerate(lignes):
        draw.text((84, y_depart + i * 70), ligne, fill=(255, 255, 255, 255), font=police_titre)

    police_foot = charger_police(26, gras=False)
    draw.line([(50, H - 95), (W - 50, H - 95)], fill=(255, 255, 255, 70), width=2)
    draw.text((50, H - 74), f"Source : {hashtag_source}", fill=(180, 200, 230, 255), font=police_foot)
    draw.text((W - 310, H - 74), "@ActuPulse365", fill=(0, 210, 255, 255), font=police_foot)

    chemin_sortie = "affiche_actu.jpg"
    canvas.convert("RGB").save(chemin_sortie, "JPEG", quality=95)
    return chemin_sortie

def publier_photo_facebook(chemin_image, legende):
    if not FB_PAGE_ID or not FB_ACCESS_TOKEN:
        print("Identifiants Facebook manquants.")
        return False

    url = f"https://facebook.com{FB_PAGE_ID}/photos"
    try:
        with open(chemin_image, "rb") as img:
            files = {"source": img}
            data = {"caption": legende, "access_token": FB_ACCESS_TOKEN}
            r = requests.post(url, files=files, data=data, timeout=40)
            res = r.json()
            if "id" in res:
                print(f"✅ Publication réussie ! ID Post : {res['id']}")
                return True
            err = res.get("error", {})
            print(f"❌ Erreur API Facebook : {err}")
            if err.get("code") == 368:
                print("🛑 COUPE-CIRCUIT ACTIVÉ : Restriction temporaire Meta (code 368).")
            return False
    except Exception as e:
        print(f"Erreur réseau Facebook : {e}")
        return False

def main():
    vus = charger_memoire()
    candidats = collecter_candidats(vus)
    print(f"📊 Bilan Actu Pulse 365 : {len(candidats)} nouvelle(s) actualité(s) détectée(s).")

    if not candidats:
        print("Aucune nouvelle actualité à publier pour ce cycle.")
        return

    candidats.sort(key=lambda x: x["priorite"])
    choisi = candidats[0] if candidats[0]["priorite"] == 1 else random.choice(candidats[:6])

    contenu = traiter_avec_gemini(choisi)
    if not contenu:
        return

    note_rt = chercher_rotten_tomatoes(contenu.get("titre_film", ""))
    texte_final = formater_legende_facebook(contenu["texte_corps"], choisi["hashtag"], note_rt)

    affiche = generer_affiche_hd(
        choisi["cat"],
        choisi["couleur"],
        contenu["titre_affiche"],
        contenu["prompt_image"],
        choisi["hashtag"]
    )

    if publier_photo_facebook(affiche, texte_final):
        vus.append(choisi["id"])
        sauvegarder_memoire(vus)

if __name__ == "__main__":
    main()
