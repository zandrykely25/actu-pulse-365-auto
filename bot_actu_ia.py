import os
import json
import time
import random
import hashlib
import re
import base64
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
CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.environ.get("CF_API_TOKEN", "").strip()

HEADERS_WEB = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
}

def u(*parts):
    return "".join(parts)

H_USGS = u("https://", "earthquake.", "usgs", ".gov/earthquakes/feed/v1.0/summary/significant_day.geojson")

SOURCES = [
    # --- PRIORITAIRES (MONDE, TECH, ESPACE, CINÉ) ---
    {"cat": "CYBER & TECH", "hashtag": "#TheHackerNews", "url": u("https://", "feeds.", "feedburner", ".com/TheHackersNews"), "couleur": (0, 195, 255), "priorite": 2},
    {"cat": "CYBER & TECH", "hashtag": "#BleepingComputer", "url": u("https://", "www.", "bleepingcomputer", ".com/feed/"), "couleur": (0, 195, 255), "priorite": 2},
    {"cat": "TECH & CHINE IT", "hashtag": "#SCMPTech", "url": u("https://", "www.", "scmp", ".com/rss/36/feed"), "couleur": (0, 210, 170), "priorite": 2},
    {"cat": "TECH & IA", "hashtag": "#Frandroid", "url": u("https://", "www.", "frandroid", ".com/feed"), "couleur": (0, 195, 255), "priorite": 2},
    {"cat": "ELON MUSK & ESPACE", "hashtag": "#SpaceNews", "url": u("https://", "spacenews", ".com/feed/"), "couleur": (180, 130, 255), "priorite": 2},
    {"cat": "ELON MUSK & ESPACE", "hashtag": "#Teslarati", "url": u("https://", "www.", "teslarati", ".com/feed/"), "couleur": (180, 130, 255), "priorite": 2},
    {"cat": "CINÉ & MARVEL", "hashtag": "#Variety", "url": u("https://", "variety", ".com/feed/"), "couleur": (255, 185, 0), "priorite": 2},
    {"cat": "CINÉ & BOX-OFFICE", "hashtag": "#Deadline", "url": u("https://", "deadline", ".com/feed/"), "couleur": (255, 185, 0), "priorite": 2},
    {"cat": "ACTU MONDE", "hashtag": "#France24", "url": u("https://", "www.", "france24", ".com/fr/rss"), "couleur": (255, 75, 95), "priorite": 2},
    {"cat": "ACTU MONDE", "hashtag": "#RFI", "url": u("https://", "www.", "rfi", ".fr/fr/rss"), "couleur": (255, 75, 95), "priorite": 2},

    # --- ACTUALITÉS HUMORISTIQUES & INSOLITES ---
    {"cat": "INSOLITE & HUMOUR", "hashtag": "#Insolite", "url": u("https://", "www.", "20minutes", ".fr/feeds/rss-insolite.xml"), "couleur": (255, 105, 180), "priorite": 3},
    {"cat": "INSOLITE & HUMOUR", "hashtag": "#OddNews", "url": u("https://", "www.", "upi", ".com/Odd_News/Odd_News.rss"), "couleur": (255, 105, 180), "priorite": 3},

    # --- ACTUALITÉS MADAGASCAR (NON PRIORITAIRES) ---
    {"cat": "ACTU MADAGASCAR", "hashtag": "#Madagascar", "url": u("https://", "lexpress", ".mg/feed/"), "couleur": (0, 200, 110), "priorite": 4},
    {"cat": "ACTU MADAGASCAR", "hashtag": "#Madagascar", "url": u("https://", "midi-madagasikara", ".mg/feed/"), "couleur": (0, 200, 110), "priorite": 4},
]

PAYS_DRAPEAUX = {
    "madagascar": "🇲🇬", "antananarivo": "🇲🇬", "toamasina": "🇲🇬", "antsiranana": "🇲🇬", "mahajanga": "🇲🇬", "malgache": "🇲🇬",
    "france": "🇫🇷", "paris": "🇫🇷", "français": "🇫🇷", "française": "🇫🇷", "macron": "🇫🇷",
    "états-unis": "🇺🇸", "etats-unis": "🇺🇸", "usa": "🇺🇸", "washington": "🇺🇸", "américain": "🇺🇸", "trump": "🇺🇸", "biden": "🇺🇸", "nasa": "🇺🇸", "spacex": "🇺🇸",
    "chine": "🇨🇳", "pékin": "🇨🇳", "chinois": "🇨🇳", "huawei": "🇨🇳", "xiaomi": "🇨🇳", "alibaba": "🇨🇳", "tencent": "🇨🇳", "byd": "🇨🇳",
    "russie": "🇷🇺", "moscou": "🇷🇺", "russe": "🇷🇺", "poutine": "🇷🇺",
    "ukraine": "🇺🇦", "kiev": "🇺🇦", "kyiv": "🇺🇦", "ukrainien": "🇺🇦",
    "japon": "🇯🇵", "tokyo": "🇯🇵", "japonais": "🇯🇵", "sony": "🇯🇵", "nintendo": "🇯🇵", "toyota": "🇯🇵",
    "corée du sud": "🇰🇷", "séoul": "🇰🇷", "samsung": "🇰🇷", "hyundai": "🇰🇷",
    "allemagne": "🇩🇪", "berlin": "🇩🇪", "allemand": "🇩🇪",
    "royaume-uni": "🇬🇧", "londres": "🇬🇧", "britannique": "🇬🇧", "angleterre": "🇬🇧",
    "canada": "🇨🇦", "ottawa": "🇨🇦", "canadien": "🇨🇦",
    "brésil": "🇧🇷", "bresil": "🇧🇷", "brésilien": "🇧🇷",
    "inde": "🇮🇳", "new delhi": "🇮🇳", "indien": "🇮🇳",
    "israël": "🇮🇱", "israel": "🇮🇱",
    "palestine": "🇵🇸", "gaza": "🇵🇸",
    "iran": "🇮🇷", "téhéran": "🇮🇷",
    "espagne": "🇪🇸", "madrid": "🇪🇸",
    "italie": "🇮🇹", "rome": "🇮🇹",
    "afrique du sud": "🇿🇦", "maroc": "🇲🇦", "algérie": "🇩🇿", "tunisie": "🇹🇳", "sénégal": "🇸🇳", "côte d'ivoire": "🇨🇮",
    "australie": "🇦🇺", "sydney": "🇦🇺",
    "suisse": "🇨🇭", "belgique": "🇧🇪", "turquie": "🇹🇷", "arabie saoudite": "🇸🇦", "émirats": "🇦🇪", "dubaï": "🇦🇪"
}

MOTS_REJET_IMAGE = [
    "logo", "default", "placeholder", "avatar", "icon", "banner", "favicon",
    "blank", "sprite", "pixel", "1x1", "spacer", "share", "og-image-default"
]

def detecter_drapeau_pays(texte):
    texte_min = texte.lower()
    drapeaux = list()
    for mot, drapeau in PAYS_DRAPEAUX.items():
        if re.search(rf"\b{re.escape(mot)}\b", texte_min):
            if drapeau not in drapeaux:
                drapeaux.append(drapeau)
        if len(drapeaux) >= 2:
            break
    return " ".join(drapeaux)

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
                    "lien": "",
                    "image_rss": "",
                    "priorite": 1
                }
    except Exception as e:
        print(f"Erreur USGS : {e}")
    return None

def extraire_image_rss(entry):
    for champ in ("media_content", "media_thumbnail", "enclosures"):
        items = entry.get(champ, list())
        if isinstance(items, list):
            for it in items:
                url = it.get("url") or it.get("href", "")
                if url.startswith("http"):
                    return url
    brut = entry.get("summary", "") + " " + entry.get("description", "")
    m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', brut, flags=re.IGNORECASE)
    if m:
        return m.group(1)
    return ""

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
                        "lien": entry.get("link", ""),
                        "image_rss": extraire_image_rss(entry),
                        "priorite": src.get("priorite", 2)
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

def rediger_contenu_ia(actu, drapeau_pays=""):
    prompt = f"""Tu es un créateur de contenu et journaliste passionné qui écrit sur Facebook pour 'Actu Pulse 365'.
Réécris intégralement cette actualité avec un ton 100% humain, naturel, fluide et chaleureux (comme un humain qui raconte une info captivante à sa communauté, zéro ton robotique, zéro phrase copiée).
Si la catégorie est 'INSOLITE & HUMOUR', adopte un ton drôle, léger et amusant qui donne envie de rigoler !
RÈGLE IMPORTANTE SUR LES EMOJIS : Ajoute un emoji expressif et bien choisi au début ou à la fin de CHAQUE phrase !
Si un drapeau de pays est indiqué ({drapeau_pays if drapeau_pays else 'Aucun'}), intègre-le naturellement dès la première phrase.
RÈGLE SUR LA QUESTION FINALE : À la toute fin de texte_fr (et traduite dans texte_en), pose une vraie question personnelle et directe inspirée de cette actualité précise pour inciter les abonnés à laisser un commentaire !
Catégorie : {actu['cat']}
Titre original : {actu['titre_brut']}
Détails : {actu['resume_brut']}

Réponds UNIQUEMENT au format JSON strict avec ces 6 clés :
{{
  "titre_affiche": "Titre très court, clair et précis en MAJUSCULES (maximum 75 caractères) résumant la vraie nouvelle",
  "texte_fr": "Post Facebook en français naturel et humain, 3 petits paragraphes aérés avec un emoji pertinent sur CHAQUE phrase et une question personnelle finale liée à l'actualité pour avoir plus de commentaires (SANS aucun lien URL et SANS hashtags)",
  "texte_en": "Traduction anglaise fidèle de texte_fr gardant exactement le même ton humain, naturel, chaleureux, les mêmes emojis sur CHAQUE phrase et la question personnelle finale (SANS aucun lien URL et SANS hashtags)",
  "sujet_wikimedia": "Si l'actualité concerne une personnalité publique précise (ex: Donald Trump, Elon Musk, Kylian Mbappé), écris uniquement son nom complet en anglais. Sinon écris AUCUN",
  "prompt_image": "Ultra-realistic bright daylight documentary photograph clearly showing the exact real-world place, object, technology or environment of this news story WITHOUT ANY HUMAN FACES OR REAL PEOPLE (e.g. modern server room in bright white light, space rocket on sunny launchpad, real geological mountains or coastline, bright cinema hall, microchip close-up). Sharp 4K focus everywhere, natural colors, NO dark shadows, NO fog, NO blur, NO text, NO logos",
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
                    premier = res["candidates"][0]
                    part = premier["content"]["parts"][0]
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

    drap = f"{drapeau_pays} " if drapeau_pays else ""
    return {
        "titre_affiche": actu["titre_brut"][:78].upper(),
        "texte_fr": f"🔥 {drap}Voici une info qui fait parler d'elle aujourd'hui !\n\n📡 {actu['titre_brut']}.\n\n💬 Et vous personnellement, comment réagissez-vous face à cette nouvelle ? Dites-le-nous en commentaire ! 👇",
        "texte_en": f"🔥 {drap}Here is a story making headlines today!\n\n📡 {actu['titre_brut']}.\n\n💬 Personally, how do you feel about this news? Let us know in the comments! 👇",
        "sujet_wikimedia": "AUCUN",
        "prompt_image": "Ultra realistic bright daylight newsroom and world technology environment, crisp 4k focus, natural colors, no people, no blur, no text",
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

def valider_image_reelle_compatible(url_img):
    if not url_img or not url_img.startswith("http"):
        return None
    url_min = url_img.lower()
    if any(mot in url_min for mot in MOTS_REJET_IMAGE):
        return None
    if url_min.endswith((".svg", ".gif", ".ico")):
        return None
    try:
        resp = requests.get(url_img, headers=HEADERS_WEB, timeout=15)
        if resp.status_code != 200 or len(resp.content) < 15000:
            return None
        img = Image.open(BytesIO(resp.content)).convert("RGB")
        w, h = img.size
        if w < 450 or h < 300:
            return None
        ratio = w / float(h)
        if ratio > 2.6 or ratio < 0.45:
            return None
        return img
    except Exception:
        return None

def recuperer_og_image_article(lien_article):
    if not lien_article:
        return ""
    try:
        r = requests.get(lien_article, headers=HEADERS_WEB, timeout=12)
        if r.status_code == 200:
            m = re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']', r.text, flags=re.IGNORECASE)
            if not m:
                m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']', r.text, flags=re.IGNORECASE)
            if m:
                return m.group(1)
    except Exception:
        pass
    return ""

def chercher_photo_reelle_wikimedia(sujet):
    if not sujet or sujet.upper() == "AUCUN":
        return None
    try:
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"filetype:bitmap {sujet}",
            "gsrnamespace": 6,
            "gsrlimit": 5,
            "prop": "imageinfo",
            "iiprop": "url|size",
            "iiurlwidth": 1200,
            "format": "json"
        }
        url_wiki = u("https://", "commons.", "wikimedia", ".org/w/api.php")
        r = requests.get(url_wiki, params=params, headers=HEADERS_WEB, timeout=15)
        if r.status_code == 200:
            pages = r.json().get("query", dict()).get("pages", dict())
            for page in pages.values():
                infos = page.get("imageinfo", list())
                if infos:
                    url_thumb = infos[0].get("thumburl") or infos[0].get("url", "")
                    img = valider_image_reelle_compatible(url_thumb)
                    if img:
                        return img
    except Exception as e:
        print(f"⚠️ Wikimedia Commons indisponible : {e}")
    return None

def recadrer_sans_deformer(img, cible_w, cible_h):
    sw, sh = img.size
    ratio_cible = cible_w / float(cible_h)
    ratio_src = sw / float(sh)
    if ratio_src > ratio_cible:
        nouv_w = int(sh * ratio_cible)
        gauche = (sw - nouv_w) // 2
        img = img.crop((gauche, 0, gauche + nouv_w, sh))
    else:
        nouv_h = int(sw / ratio_cible)
        haut = (sh - nouv_h) // 4
        img = img.crop((0, haut, sw, haut + nouv_h))
    return img.resize((cible_w, cible_h), Image.Resampling.LANCZOS)

def generer_fond_multi_plateformes(actu, contenu_ia, couleur_cat):
    W, H = 1080, 1350
    sujet_wiki = contenu_ia.get("sujet_wikimedia", "AUCUN")
    prompt_image = contenu_ia.get("prompt_image", "")

    # --- PRIORITÉ 1 : IMAGE RÉELLE COMPATIBLE À L'ÉVÉNEMENT ---
    print("🔍 Vérification des images réelles (Priorité 1)...")
    urls_reelles = list()
    if actu.get("image_rss"):
        urls_reelles.append(actu["image_rss"])
    og_url = recuperer_og_image_article(actu.get("lien", ""))
    if og_url and og_url not in urls_reelles:
        urls_reelles.append(og_url)

    for url_photo in urls_reelles:
        img_reelle = valider_image_reelle_compatible(url_photo)
        if img_reelle:
            print("✅ [IMAGE - PRIORITÉ 1 : PHOTO RÉELLE ARTICLE] Image réelle compatible validée !")
            return recadrer_sans_deformer(img_reelle, W, H)

    if sujet_wiki and sujet_wiki.upper() != "AUCUN":
        img_wiki = chercher_photo_reelle_wikimedia(sujet_wiki)
        if img_wiki:
            print(f"✅ [IMAGE - PRIORITÉ 1 : PHOTO RÉELLE WIKIMEDIA] Photo réelle trouvée pour '{sujet_wiki}' !")
            return recadrer_sans_deformer(img_wiki, W, H)

    # --- PRIORITÉ 2 : CLOUDFLARE WORKERS AI (SANS VISAGE DE VRAIE PERSONNE) ---
    print("ℹ️ Aucune photo réelle compatible -> Passage à [IMAGE - PRIORITÉ 2 : CLOUDFLARE WORKERS AI]...")
    prompt_ultra_net = (
        f"{prompt_image}, photorealistic raw DSLR photo, bright natural daylight, "
        "crystal clear sharp focus from foreground to background, f/8 deep depth of field, "
        "4k ultra HD, zero blur, zero noise, natural true-to-life colors, "
        "no human faces, no real people, no dark shadows, no text, no watermark"
    )

    if CF_ACCOUNT_ID and CF_API_TOKEN:
        url_cf = u("https://", "api.", "cloudflare", f".com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell")
        headers_cf = {
            "Authorization": f"Bearer {CF_API_TOKEN}",
            "Content-Type": "application/json"
        }
        try:
            resp = requests.post(url_cf, headers=headers_cf, json={"prompt": prompt_ultra_net, "num_steps": 6}, timeout=40)
            if resp.status_code == 200:
                ctype = resp.headers.get("Content-Type", "")
                if "application/json" in ctype:
                    b64 = resp.json().get("result", dict()).get("image", "")
                    if b64:
                        print("🎨 [IMAGE - PRIORITÉ 2 : CLOUDFLARE WORKERS AI] Photo HD 4K générée avec succès !")
                        return recadrer_sans_deformer(Image.open(BytesIO(base64.b64decode(b64))).convert("RGB"), W, H)
                elif len(resp.content) > 15000:
                    print("🎨 [IMAGE - PRIORITÉ 2 : CLOUDFLARE WORKERS AI] Photo HD 4K générée avec succès !")
                    return recadrer_sans_deformer(Image.open(BytesIO(resp.content)).convert("RGB"), W, H)
            else:
                print(f"⚠️ Cloudflare Workers AI HTTP {resp.status_code} : {resp.text[:160]}")
        except Exception as e:
            print(f"⚠️ Cloudflare Workers AI échec : {e}")
    else:
        print("⚠️ Secrets CF_ACCOUNT_ID ou CF_API_TOKEN manquants.")

    print("🎨 [IMAGE - PRIORITÉ 3 : SECOURS STUDIO LOCAL] Utilisation du fond graphique HD Studio")
    fond = Image.new("RGB", (W, H), (18, 28, 52))
    draw_bg = ImageDraw.Draw(fond)
    c0, c1, c2 = couleur_cat[0], couleur_cat[1], couleur_cat[2]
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
        if bbox[2] - bbox[0] <= largeur_max:
            ligne_courante = test
        else:
            if ligne_courante:
                lignes.append(ligne_courante)
            ligne_courante = mot
    if ligne_courante:
        lignes.append(ligne_courante)
    return lignes[:4]

def generer_affiche_hd(actu, couleur_cat, titre_affiche, contenu_ia, hashtag_source):
    W, H = 1080, 1350
    cat = actu["cat"]
    fond = generer_fond_multi_plateformes(actu, contenu_ia, couleur_cat)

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
    w_cat = bbox_cat[2] - bbox_cat[0] + 44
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

        drapeau = detecter_drapeau_pays(f"{choisi['titre_brut']} {choisi['resume_brut']} {choisi['cat']}")
        if drapeau:
            print(f"🏳️ Drapeau détecté pour cette actualité : {drapeau}")

        contenu = rediger_contenu_ia(choisi, drapeau)
        if not contenu:
            continue

        note_rt = chercher_rotten_tomatoes(contenu.get("titre_film", ""))
        texte_fr = contenu.get("texte_fr", contenu.get("texte_corps", ""))
        texte_en = contenu.get("texte_en", "")
        texte_final = formater_legende_bilingue(texte_fr, texte_en, choisi["hashtag"], note_rt)

        affiche = generer_affiche_hd(
            choisi,
            choisi["couleur"],
            contenu["titre_affiche"],
            contenu,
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
