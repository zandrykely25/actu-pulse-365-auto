import os
import json
import time
import random
import hashlib
import re
from io import BytesIO
from urllib.parse import quote
import requests
import feedparser
from PIL import Image, ImageDraw, ImageFont

# ==============================================================================
# CONFIGURATION & PROTECTIONS ANTI-SPAM ACTU PULSE 365
# ==============================================================================
FICHIER_MEMOIRE = "actus_vues.json"
MAX_POSTS_PAR_CYCLE = 2
PAUSE_ENTRE_POSTS_SEC = 180
INTERVALLE_MIN_CYCLES_MIN = 22
MAX_POSTS_PAR_JOUR = 75

FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()
FB_ACCESS_TOKEN = os.environ.get("FB_ACCESS_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
OMDB_API_KEY = os.environ.get("OMDB_API_KEY", "").strip()

def u(*parts):
    return "".join(parts)

H_USGS = u("https://", "earthquake.", "usgs", ".gov/earthquakes/feed/v1.0/summary/significant_day.geojson")

SOURCES = [
    {"cat": "CYBER & TECH", "hashtag": "#TheHackerNews", "url": u("https://", "feeds.", "feedburner", ".com/TheHackersNews"), "couleur": (0, 195, 255)},
    {"cat": "CYBER & TECH", "hashtag": "#BleepingComputer", "url": u("https://", "www.", "bleepingcomputer", ".com/feed/"), "couleur": (0, 195, 255)},
    {"cat": "TECH & CHINE IT", "hashtag": "#SCMPTech", "url": u("https://", "www.", "scmp", ".com/rss/36/feed"), "couleur": (0, 210, 170)},
    {"cat": "TECH & IA", "hashtag": "#Frandroid", "url": u("https://", "www.", "frandroid", ".com/feed"), "couleur": (0, 195, 255)},
    {"cat": "ELON MUSK & ESPACE", "hashtag": "#SpaceNews", "url": u("https://", "spacenews", ".com/feed/"), "couleur": (180, 130, 255)},
    {"cat": "ELON MUSK & ESPACE", "hashtag": "#Teslarati", "url": u("https://", "www.", "teslarati", ".com/feed/"), "couleur": (180, 130, 255)},
    {"cat": "CINÉ & MARVEL", "hashtag": "#Variety", "url": u("https://", "variety", ".com/feed/"), "couleur": (255, 185, 0)},
    {"cat": "CINÉ & BOX-OFFICE", "hashtag": "#Deadline", "url": u("https://", "deadline", ".com/feed/"), "couleur": (255, 185, 0)},
    {"cat": "ACTU MONDE", "hashtag": "#France24", "url": u("https://", "www.", "france24", ".com/fr/rss"), "couleur": (255, 75, 95)},
    {"cat": "ACTU MONDE", "hashtag": "#RFI", "url": u("https://", "www.", "rfi", ".fr/fr/rss"), "couleur": (255, 75, 95)},
]

def convertir_gras_unicode(texte):
    normal = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    gras   = "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵"
    return texte.translate(str.maketrans(normal, gras))

def formater_bloc_gras(texte):
    lignes_finales = list()
    for ligne in texte.splitlines():
        if "#" in ligne:
            lignes_finales.append(ligne)
        else:
            lignes_finales.append(convertir_gras_unicode(ligne))
    return "\n".join(lignes_finales).strip()

def formater_legende_bilingue(texte_fr, texte_en, hashtag_source, note_rt=""):
    bloc_fr = formater_bloc_gras(texte_fr)
    bloc_en = formater_bloc_gras(texte_en)
    resultat = f"{bloc_fr}\n\n━━━━━━━━━━\n🇬🇧 {bloc_en}"
    if note_rt:
        resultat += f"\n\n{convertir_gras_unicode(note_rt)}"
    resultat += f"\n\nSource : {hashtag_source} #ActuPulse365"
    return resultat

def charger_memoire():
    if os.path.exists(FICHIER_MEMOIRE):
        try:
            with open(FICHIER_MEMOIRE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return {"ids": data, "timestamps": list()}
                return {"ids": data.get("ids", list()), "timestamps": data.get("timestamps", list())}
        except Exception:
            pass
    return {"ids": list(), "timestamps": list()}

def sauvegarder_memoire(mem):
    maintenant = time.time()
    mem["ids"] = mem["ids"][-800:]
    mem["timestamps"] = [t for t in mem["timestamps"] if maintenant - t < 86400]
    with open(FICHIER_MEMOIRE, "w", encoding="utf-8") as f:
        json.dump(mem, f, ensure_ascii=False, indent=2)

def verifier_cadence_anti_spam(mem):
    maintenant = time.time()
    recents_24h = [t for t in mem["timestamps"] if maintenant - t < 86400]
    if len(recents_24h) >= MAX_POSTS_PAR_JOUR:
        print(f"🛑 Plafond quotidien atteint ({len(recents_24h)}/{MAX_POSTS_PAR_JOUR} posts sur 24h). Pause anti-spam.")
        return False
    if recents_24h:
        ecart_min = (maintenant - max(recents_24h)) / 60.0
        if ecart_min < INTERVALLE_MIN_CYCLES_MIN:
            print(f"⏳ Cadence protégée : dernier post il y a {ecart_min:.1f} min (minimum requis : {INTERVALLE_MIN_CYCLES_MIN} min).")
            return False
    return True

def generer_id(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]
def verifier_seismes_usgs(vus_ids):
    try:
        r = requests.get(H_USGS, timeout=15)
        data = r.json()
        for feat in data.get("features", list()):
            props = feat.get("properties", dict())
            mag = props.get("mag", 0)
            place = props.get("place", "Zone inconnue")
            tsunami = props.get("tsunami", 0)
            eq_id = "usgs_" + str(feat.get("id"))
            if mag >= 6.0 and eq_id not in vus_ids:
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

def collecter_candidats(vus_ids):
    candidats = list()
    seisme = verifier_seismes_usgs(vus_ids)
    if seisme:
        candidats.append(seisme)

    sources_melangees = list(SOURCES)
    random.shuffle(sources_melangees)

    for src in sources_melangees:
        try:
            feed = feedparser.parse(src["url"])
            for entry in feed.entries[:4]:
                titre = entry.get("title", "").strip()
                resume = re.sub(r"<[^>]+>", "", entry.get("summary", entry.get("description", ""))).strip()
                uid = generer_id(titre)
                if titre and uid not in vus_ids:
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
        url = u("http://", "www.", "omdbapi", f".com/?t={quote(titre_film)}&apikey={OMDB_API_KEY}")
        r = requests.get(url, timeout=10).json()
        if r.get("Response") == "True":
            for rating in r.get("Ratings", list()):
                if rating.get("Source") == "Rotten Tomatoes":
                    return f"🍅 Score Rotten Tomatoes ({r.get('Title')}) : {rating.get('Value')}"
    except Exception:
        pass
    return ""

def extraire_json_propre(texte):
    texte = texte.strip()
    if "```" in texte:
        texte = re.sub(r"^```(?:json)?|```$", "", texte, flags=re.MULTILINE).strip()
    return json.loads(texte)

def rediger_contenu_ia(actu):
    prompt = f"""Tu es un créateur de contenu et journaliste passionné qui écrit sur Facebook pour 'Actu Pulse 365'.
Réécris intégralement cette actualité avec un ton 100% humain, naturel, fluide et chaleureux (comme un humain qui raconte une info captivante à sa communauté, zéro ton robotique, zéro phrase copiée).
RÈGLE IMPORTANTE SUR LES EMOJIS : Ajoute un emoji expressif et bien choisi au début ou à la fin de CHAQUE phrase !
Catégorie : {actu['cat']}
Titre original : {actu['titre_brut']}
Détails : {actu['resume_brut']}

Réponds UNIQUEMENT au format JSON strict avec ces 5 clés :
{{
  "titre_affiche": "Titre très court, clair et précis en MAJUSCULES (maximum 75 caractères) résumant la vraie nouvelle",
  "texte_fr": "Post Facebook en français naturel et humain, 3 petits paragraphes aérés avec un emoji pertinent sur CHAQUE phrase et une question finale engageante (SANS aucun lien URL et SANS hashtags)",
  "texte_en": "Traduction anglaise fidèle de texte_fr gardant exactement le même ton humain, naturel, chaleureux et les mêmes emojis sur CHAQUE phrase (SANS aucun lien URL et SANS hashtags)",
  "prompt_image": "Ultra-realistic bright daylight documentary photograph clearly showing the exact real-world subject, technology, place or event of this news story (e.g. modern server room in bright white light, space rocket on sunny launchpad, real geological mountains or coastline, bright cinema hall, microchip close-up). Sharp 4K focus everywhere, natural colors, NO dark shadows, NO fog, NO blur, NO neon sci-fi, NO text, NO logos",
  "titre_film": "Exact English movie or series title if about cinema/Marvel/box-office, otherwise empty string"
}}"""

    if GEMINI_API_KEY:
        modeles = ["gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash"]
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}
        }
        for mod in modeles:
            url = u("https://", "generativelanguage.", "googleapis", f".com/v1beta/models/{mod}:generateContent?key={GEMINI_API_KEY}")
            try:
                r = requests.post(url, json=payload, timeout=30)
                res = r.json()
                if "candidates" in res:
                    print(f"✅ Texte bilingue humanisé rédigé via Gemini ({mod})")
                    premier = res["candidates"].__getitem__(0)
                    part = premier["content"]["parts"].__getitem__(0)
                    return extraire_json_propre(part["text"])
            except Exception as e:
                print(f"⚠️ Gemini {mod} indisponible : {e}")

    try:
        url_secours = u("https://", "text.", "pollinations", ".ai/")
        r = requests.post(url_secours, json={"messages": [{"role": "user", "content": prompt}], "model": "openai"}, timeout=35)
        if r.status_code == 200 and "{" in r.text:
            print("✅ Texte bilingue rédigé via IA de secours (Pollinations)")
            return extraire_json_propre(r.text)
    except Exception as e:
        print(f"⚠️ IA texte de secours indisponible : {e}")

    return {
        "titre_affiche": actu["titre_brut"][:78].upper(),
        "texte_fr": f"🔥 Voici une info qui fait parler d'elle aujourd'hui !\n\n📡 {actu['titre_brut']}.\n\n💬 Qu'est-ce que vous en pensez de votre côté ? 👇",
        "texte_en": f"🔥 Here is a story making headlines today!\n\n📡 {actu['titre_brut']}.\n\n💬 What do you think about this? 👇",
        "prompt_image": f"Ultra realistic bright daylight news photograph clearly showing {actu['titre_brut'][:90]}, crisp 4k focus, natural colors, no blur, no text",
        "titre_film": ""
    }
def charger_police(taille, gras=True):
    chemin_poppins = "/tmp/Poppins-ExtraBold.ttf" if gras else "/tmp/Poppins-Medium.ttf"
    nom_fichier = "Poppins-ExtraBold.ttf" if gras else "Poppins-Medium.ttf"
    url_poppins = u("https://", "github", ".com/google/fonts/raw/main/ofl/poppins/", nom_fichier)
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

def generer_fond_multi_plateformes(prompt_image, couleur_cat):
    W, H = 1080, 1350
    seed = random.randint(1, 999999)
    prompt_ultra_net = (
        f"{prompt_image}, photorealistic raw DSLR photo, bright natural daylight, "
        "crystal clear sharp focus from foreground to background, f/8 deep depth of field, "
        "4k ultra HD, zero blur, zero noise, natural true-to-life colors, no dark shadows, no text, no watermark"
    )

    for modele_img in ["flux", "turbo"]:
        url_img = u("https://", "image.", "pollinations", f".ai/prompt/{quote(prompt_ultra_net)}?width=1080&height=1350&seed={seed}&model={modele_img}&enhance=true&nologo=true")
        try:
            resp = requests.get(url_img, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 15000:
                print(f"🎨 Photo HD 4K générée via Pollinations ({modele_img})")
                return Image.open(BytesIO(resp.content)).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
        except Exception as e:
            print(f"⚠️ Pollinations ({modele_img}) échec : {e}")

    try:
        url_horde = u("https://", "stablehorde", ".net/api/v2/generate/async")
        headers = {"apikey": "0000000000", "Client-Agent": "ActuPulse365:1.0:bot"}
        payload = {
            "prompt": prompt_ultra_net,
            "params": {"width": 768, "height": 960, "steps": 25, "n": 1},
            "nsfw": False
        }
        r = requests.post(url_horde, json=payload, headers=headers, timeout=20).json()
        req_id = r.get("id")
        if req_id:
            url_check = u("https://", "stablehorde", f".net/api/v2/generate/status/{req_id}")
            for _ in range(12):
                time.sleep(5)
                st = requests.get(url_check, timeout=15).json()
                if st.get("done") and st.get("generations"):
                    gen0 = st["generations"].__getitem__(0)
                    img_url = gen0.get("img")
                    if img_url:
                        img_data = requests.get(img_url, timeout=30).content
                        print("🎨 Photo HD générée via plateforme de secours AI Horde")
                        return Image.open(BytesIO(img_data)).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    except Exception as e:
        print(f"⚠️ AI Horde échec : {e}")

    print("🎨 Utilisation du fond graphique HD Studio (secours local)")
    fond = Image.new("RGB", (W, H), (18, 28, 52))
    draw_bg = ImageDraw.Draw(fond)
    c0, c1, c2 = couleur_cat.__getitem__(0), couleur_cat.__getitem__(1), couleur_cat.__getitem__(2)
    for y in range(H):
        ratio = y / H
        r_col = int(18 + c0 * 0.22 * (1 - ratio))
        g_col = int(28 + c1 * 0.22 * (1 - ratio))
        b_col = int(52 + c2 * 0.25 * (1 - ratio))
        draw_bg.line([(0, y), (W, y)], fill=(r_col, g_col, b_col))
    return fond

def decouper_texte(draw, texte, police, largeur_max):
    mots = texte.split()
    lignes, ligne_courante = list(), ""
    for mot in mots:
        test = f"{ligne_courante} {mot}".strip()
        bbox = draw.textbbox((0, 0), test, font=police)
        if bbox.__getitem__(2) - bbox.__getitem__(0) <= largeur_max:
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
    fond = generer_fond_multi_plateformes(prompt_image, couleur_cat)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    for y in range(760, H):
        alpha = int(min(248, ((y - 760) / (H - 760)) ** 1.15 * 255))
        draw_ov.rectangle([(0, y), (W, y + 1)], fill=(8, 12, 22, alpha))

    draw_ov.rectangle([(0, 0), (W, 115)], fill=(8, 12, 22, 135))
    canvas = Image.alpha_composite(fond.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(canvas)

    police_logo = charger_police(36, gras=True)
    draw.text((50, 38), "ACTU PULSE", fill=(255, 255, 255, 255), font=police_logo)
    draw.text((295, 38), "365", fill=(0, 210, 255, 255), font=police_logo)

    police_badge = charger_police(26, gras=True)
    bbox_cat = draw.textbbox((0, 0), cat, font=police_badge)
    w_cat = bbox_cat.__getitem__(2) - bbox_cat.__getitem__(0) + 44
    x_badge = W - w_cat - 50
    draw.rounded_rectangle([(x_badge, 34), (W - 50, 88)], radius=12, fill=couleur_cat + (245,))
    draw.text((x_badge + 22, 44), cat, fill=(10, 14, 26, 255), font=police_badge)

    police_titre = charger_police(54, gras=True)
    lignes = decouper_texte(draw, titre_affiche, police_titre, W - 130)
    y_depart = H - 155 - (len(lignes) * 70)
    draw.rectangle([(50, y_depart), (64, y_depart + len(lignes) * 70 - 10)], fill=couleur_cat + (255,))

    for i, ligne in enumerate(lignes):
        draw.text((84, y_depart + i * 70), ligne, fill=(255, 255, 255, 255), font=police_titre)

    police_foot = charger_police(26, gras=False)
    draw.line([(50, H - 95), (W - 50, H - 95)], fill=(255, 255, 255, 85), width=2)
    draw.text((50, H - 74), f"Source : {hashtag_source}", fill=(200, 220, 245, 255), font=police_foot)
    draw.text((W - 310, H - 74), "@ActuPulse365", fill=(0, 210, 255, 255), font=police_foot)

    chemin_sortie = "affiche_actu.jpg"
    canvas.convert("RGB").save(chemin_sortie, "JPEG", quality=98, subsampling=0)
    return chemin_sortie

def publier_photo_facebook(chemin_image, legende):
    if not FB_PAGE_ID or not FB_ACCESS_TOKEN:
        print("❌ Identifiants Facebook manquants.")
        return "ERROR"

    url = u("https://", "graph.", "facebook", f".com/v21.0/{FB_PAGE_ID}/photos")
    try:
        with open(chemin_image, "rb") as img:
            files = {"source": img}
            data = {"caption": legende, "access_token": FB_ACCESS_TOKEN}
            r = requests.post(url, files=files, data=data, timeout=40)
            res = r.json()
            if "id" in res:
                print(f"✅ Publication réussie ! ID Post : {res['id']}")
                return "OK"
            err = res.get("error", dict())
            print(f"❌ Erreur API Facebook : {err}")
            if err.get("code") == 368:
                print("🛑 COUPE-CIRCUIT ACTIVÉ : Restriction temporaire Meta (code 368).")
                return "SPAM_BLOCK"
            return "ERROR"
    except Exception as e:
        print(f"Erreur réseau Facebook : {e}")
        return "ERROR"

def main():
    mem = charger_memoire()
    if not verifier_cadence_anti_spam(mem):
        return

    candidats = collecter_candidats(mem["ids"])
    print(f"📊 Bilan Actu Pulse 365 : {len(candidats)} nouvelle(s) actualité(s) détectée(s).")

    if not candidats:
        print("Aucune nouvelle actualité à publier pour ce cycle.")
        return

    candidats.sort(key=lambda x: x["priorite"])
    selection = list()
    categories_deja_prises = set()
    for c in candidats:
        if c["cat"] not in categories_deja_prises or c["priorite"] == 1:
            selection.append(c)
            categories_deja_prises.add(c["cat"])
        if len(selection) >= MAX_POSTS_PAR_CYCLE:
            break

    for index, choisi in enumerate(selection):
        if index > 0:
            pause = PAUSE_ENTRE_POSTS_SEC + random.randint(10, 40)
            print(f"⏱️ Pause de sécurité de {pause}s avant la 2e publication...")
            time.sleep(pause)

        contenu = rediger_contenu_ia(choisi)
        if not contenu:
            continue

        note_rt = chercher_rotten_tomatoes(contenu.get("titre_film", ""))
        texte_fr = contenu.get("texte_fr", contenu.get("texte_corps", ""))
        texte_en = contenu.get("texte_en", "")
        texte_final = formater_legende_bilingue(texte_fr, texte_en, choisi["hashtag"], note_rt)

        affiche = generer_affiche_hd(
            choisi["cat"],
            choisi["couleur"],
            contenu["titre_affiche"],
            contenu["prompt_image"],
            choisi["hashtag"]
        )

        statut = publier_photo_facebook(affiche, texte_final)
        if statut == "OK":
            mem["ids"].append(choisi["id"])
            mem["timestamps"].append(time.time())
            sauvegarder_memoire(mem)
        elif statut == "SPAM_BLOCK":
            break

if __name__ == "__main__":
    main()
