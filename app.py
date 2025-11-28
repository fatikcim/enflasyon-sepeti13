import streamlit as st
import pandas as pd
import numpy as np
import time
import re
import io
import warnings
import cloudscraper  # HIZLANDIRICI
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup

# Uyarıları gizle
warnings.filterwarnings('ignore')

# Sayfa Ayarları
st.set_page_config(page_title="TÜFE Hesaplayıcı (Turbo)", page_icon="🚀", layout="wide")

st.title("🚀 Enflasyon Sepeti Hesaplayıcı (Turbo Hız)")
st.markdown("""
Bu uygulama:
1. **Ürünleri** Selenium (Headless) ile tarar (Bot korumasını aşmak için).
2. **Toplu Verileri** (Yakıt, Su, Baro vb.) CloudScraper ile çeker (**Anında yanıt**).
""")


# --- 1. MOTOR AYARLARI (SELENIUM) ---
@st.cache_resource
def get_driver():
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")

    # HIZ İÇİN GÖRSELLERİ KAPATMA
    prefs = {
        "profile.managed_default_content_settings.images": 2,
        "profile.default_content_setting_values.notifications": 2,
    }
    chrome_options.add_experimental_option("prefs", prefs)

    # BOT KORUMASINI AŞMA
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    chrome_options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")

    driver = webdriver.Chrome(options=chrome_options)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return driver


# --- 2. YARDIMCI MOTOR (CLOUDSCRAPER - HIZLI) ---
def get_scraper():
    return cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})


def clean_price(price_str):
    if not price_str: return 0.0
    try:
        clean = str(price_str).replace('₺', '').replace('TL', '').replace(' TL', '').strip()
        clean = clean.replace('\n', '').replace('\r', '')
        # Türkiye formatı: 1.250,50 -> 1250.50
        if '.' in clean and ',' in clean: clean = clean.replace('.', '')
        clean = clean.replace(',', '.')
        clean = re.sub(r"[^0-9.]", "", clean)
        return float(clean)
    except:
        return 0.0


# --- 3. TEKİL ÜRÜN TARAMA (SELENIUM İLE) ---

def fetch_generic_product(driver, url, source_type):
    """Tekil e-ticaret ürünleri için (Onur, Koton, Flo vb.)"""
    try:
        driver.get(url)
        # Çok kısa bekleme (0.2sn)
        time.sleep(0.2)

        fiyat = 0.0
        isim = ""

        if source_type == "onur":
            try:
                elem = driver.find_element(By.CLASS_NAME, "spanFiyat")
                fiyat = clean_price(elem.text)
                name_elem = driver.find_element(By.CSS_SELECTOR, "div.ProductName h1")
                isim = name_elem.text
            except:
                pass

        elif source_type == "koton":
            try:
                try:
                    elem = driver.find_element(By.CSS_SELECTOR, ".price__price")
                except:
                    elem = driver.find_element(By.CSS_SELECTOR, ".product-price")
                fiyat = clean_price(elem.text)
                name_elem = driver.find_element(By.CSS_SELECTOR, "h1.product-info__header-title")
                isim = name_elem.text
            except:
                pass

        elif source_type == "flo":
            try:
                elem = driver.find_element(By.CLASS_NAME, "product-pricing-one__price")
                fiyat = clean_price(elem.text)
                name_elem = driver.find_element(By.CLASS_NAME, "js-product-name")
                isim = name_elem.text
            except:
                pass

        elif source_type == "istikbal":
            try:
                try:
                    elem = driver.find_element(By.CLASS_NAME, "product-price-new")
                except:
                    elem = driver.find_element(By.CLASS_NAME, "new-price")
                fiyat = clean_price(elem.text)
                name_elem = driver.find_element(By.CLASS_NAME, "product-title")
                isim = name_elem.text
            except:
                pass

        elif source_type == "arcelik":
            try:
                try:
                    elem = driver.find_element(By.CSS_SELECTOR, ".product-price")
                except:
                    elem = driver.find_element(By.CSS_SELECTOR, ".product-new-price")
                fiyat = clean_price(elem.text)
                name_elem = driver.find_element(By.CSS_SELECTOR, "h1.product-name")
                isim = name_elem.text
            except:
                pass

        elif source_type == "dr":
            try:
                try:
                    elem = driver.find_element(By.CSS_SELECTOR, ".current-price")
                except:
                    elem = driver.find_element(By.CSS_SELECTOR, ".sale-price")
                fiyat = clean_price(elem.text)
                name_elem = driver.find_element(By.CSS_SELECTOR, "h1.product-name")
                if not name_elem: name_elem = driver.find_element(By.CSS_SELECTOR, "h1.fs-7")
                isim = name_elem.text
            except:
                pass

        return isim, fiyat
    except:
        return "", 0.0


# --- 4. TOPLU VERİ ÇEKME (CLOUDSCRAPER İLE HIZLI) ---

def fetch_bulk_data_fast(bugun_tarih):
    """
    Bu fonksiyon Selenium kullanmaz.
    Doğrudan HTML'i çeker ve BeautifulSoup ile parse eder. Çok daha hızlıdır.
    """
    data = []
    scraper = get_scraper()

    # 1. YAKIT (Petrol Ofisi)
    try:
        resp = scraper.get("https://www.petrolofisi.com.tr/akaryakit-fiyatlari", timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            row = soup.select_one("tr.price-row.district-03431")  # İstanbul Avrupa
            if row:
                cols = row.find_all("td")[1:]
                yakitlar = ["Benzin", "Motorin", "Gaz"]
                for i, col in enumerate(cols[:3]):
                    data.append({"Kategori": "Yakıt", "Ürün İsmi": yakitlar[i],
                                 f'Fiyat ({bugun_tarih})': clean_price(col.text)})
    except:
        pass

    # 2. SU (İSKİ)
    try:
        resp = scraper.get("https://iski.istanbul/abone-hizmetleri/abone-rehberi/su-birim-fiyatlari/", timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("tbody tr")
            for row in rows:
                if "Konut 1" in row.text:
                    cols = row.find_all("td")
                    if len(cols) >= 4:
                        data.append({"Kategori": "Su", "Ürün İsmi": "Konut 1. Kademe",
                                     f'Fiyat ({bugun_tarih})': clean_price(cols[3].text)})
                        break
    except:
        pass

    # 3. METRO
    try:
        resp = scraper.get("https://www.metro.istanbul/seferdurumlari/biletucretleri", timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            prices = soup.select("ul.price2 span.float-right")
            names = soup.select("ul.price2 span.float-left")
            for i in range(min(2, len(prices))):
                data.append({"Kategori": "Ulaşım", "Ürün İsmi": names[i].text.strip(),
                             f'Fiyat ({bugun_tarih})': clean_price(prices[i].text)})
    except:
        pass

    # 4. BARO
    try:
        resp = scraper.get("https://www.istanbulbarosu.org.tr/ucrettarifeleri.aspx", timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("tr")
            for row in rows:
                cols = row.find_all("td")
                if len(cols) == 3 and "Resmî" not in cols[1].text:
                    f = clean_price(cols[2].text)
                    if f > 0:
                        data.append(
                            {"Kategori": "Avukatlık", "Ürün İsmi": cols[1].text.strip(), f'Fiyat ({bugun_tarih})': f})
    except:
        pass

    # 5. NOTER
    try:
        resp = scraper.get("https://kadimhukuk.com.tr/makale/noter-ucretleri/", timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("tr")
            for row in rows:
                cols = row.find_all("td")
                if len(cols) == 2 and "Sözleşme" in cols[0].text:
                    data.append({"Kategori": "Noter", "Ürün İsmi": cols[0].text.strip(),
                                 f'Fiyat ({bugun_tarih})': clean_price(cols[1].text)})
    except:
        pass

    # 6. YURT (İTÜ)
    try:
        resp = scraper.get("https://yurtburs.itu.edu.tr/yurt/yurt-ucretleri", timeout=5)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("table tr")
            for row in rows[2:5]:  # İlk 3 yurt
                cols = row.find_all("td")
                if len(cols) > 2:
                    data.append({"Kategori": "Yurt", "Ürün İsmi": cols[1].text.strip(),
                                 f'Fiyat ({bugun_tarih})': clean_price(cols[-1].text)})
    except:
        pass

    return data


# --- LİSTELER ---

gida = {
    "Taze Sebzeler": {
        "Carliston Biber": "https://www.onurmarket.com/biber-carliston-kg--8101",
        "Soğan": "https://www.onurmarket.com/sogan-kuru-dokme-kg--8102",
        "Salatalık": "https://www.onurmarket.com/salatalik-kg--8140",
        "Patlıcan": "https://www.onurmarket.com/patlican-kemer-kg",
        "Taze Fasulye": "https://www.onurmarket.com/-m-fasulye-borulce-kg--8044",
        "Limon": "https://www.onurmarket.com/limon-kg--7965",
        "Maydanoz": "https://www.onurmarket.com/maydanoz-adet--8043"
    },
    "Meyveler": {
        "Domates": "https://www.onurmarket.com/domates-kg--8126",
        "Elma": "https://www.onurmarket.com/elma-starking-kg--7896",
        "Muz": "https://www.onurmarket.com/ithal-muz-kg",
        "Üzüm": "https://www.onurmarket.com/uzum-muskule-kg--7878",
        "Armut": "https://www.onurmarket.com/armut-santa-maria-kg--7997"
    },
    "Ekmek": {
        "Tost Ekmeği": "https://www.onurmarket.com/untad-premium-18-dilim-tost-ekmegi-440-gr-",
        "Tam Buğday Ekmek": "https://www.onurmarket.com/-x.untad-kepek-ekmek-500-gr--48750"
    },
    "Kırmızı Et": {"Dana Eti": "https://www.onurmarket.com/-ksp.et-dana-antrikot-kg--121"},
    "Diğer Fırıncılık": {"Baklava": "https://www.onurmarket.com/seyidoglu-helva-sade-baklava-dilimli-kg-113817"},
    "Beyaz Et": {"Tavuk Eti": "https://www.onurmarket.com/butun-pilic-kg"},
    "Sıvı Yağlar": {
        "Zeytin Yağı": "https://www.onurmarket.com/-komili-sizma-soguk-sikma-500-ml--21344",
        "Ayçiçek Yağı": "https://www.onurmarket.com/-komili-aycicek-pet-4-lt--69469"
    },
    "Peynir": {
        "Kaşar Peyniri": "https://www.onurmarket.com/-ekici-taze-kasar-peyniri-600-gr--70716",
        "Beyaz Peynir": "https://www.onurmarket.com/-icim-peynir-t.yagli-900-gr--60239"
    },
    "Konserve": {
        "Salça": "https://www.onurmarket.com/-tat-salca-cam-710-gr--7612",
        "Turşu": "https://www.onurmarket.com/-kuhne-tursu-kornison-670gr-tuzu-az--76068"
    },
    "Diğer Gıda": {
        "Yumurta": "https://www.onurmarket.com/onur-bereket-yumurta-30lu-53-63-gr-115742",
        "Çay": "https://www.onurmarket.com/-caykur-tiryaki-1000-gr--3947",
        "Süt": "https://www.onurmarket.com/pinar-sut-25-yagli-1-lt-115056",
        "Patates": "https://www.onurmarket.com/patates-kg--8095"
    }
}

giyim = {
    "Erkek Gİyim": {
        "Gömlek1": "https://www.koton.com/pamuklu-slim-fit-uzun-kollu-italyan-yaka-gomlek-lacivert-4022961-2/",
        "Gömlek2": "https://www.koton.com/pamuk-karisimli-klasik-regular-fit-uzun-kollu-dugmeli-yarim-italyan-yaka-gomlek-mavi-4027614/",
        "Gömlek3": "https://www.koton.com/pamuk-karisimli-klasik-regular-fit-uzun-kollu-dugmeli-yarim-italyan-yaka-gomlek-beyaz-4027613/",
        "Pantolon1": "https://www.koton.com/straight-fit-kot-pantolon-mark-jean-siyah-3956949/",
        "Pantolon2": "https://www.koton.com/pamuklu-dugmeli-slim-fit-jean-pantolon-brad-jean-indigo-3969839-2/",
        "Pantolon3": "https://www.koton.com/dugmeli-pamuk-karisimli-cep-detayli-kumas-pantolon-gri-4019961/"
    },
    "Kadın Giyim": {
        "Gömlek1": "https://www.koton.com/kemer-detayli-dik-yaka-midi-boy-kolsuz-elbise-siyah-3965398-1/",
        "Gömlek2": "https://www.koton.com/kolsuz-mini-polo-yaka-elbise-siyah-4030986/",
        "Gömlek3": "https://www.koton.com/dugmeli-kusakli-cepli-kolsuz-midi-boy-gomlek-elbise-lacivert-4018384/",
        "Pantolon1": "https://www.koton.com/yuksek-bel-cigarette-pantolon-cepli-slim-fit-3935102/",
        "Pantolon2": "https://www.koton.com/yuksek-bel-slim-fit-yipratilmis-ispanyol-paca-denim-pantolon-flare-jeans-dark-indigo-3965821-2/",
        "Pantolon3": "https://www.koton.com/yuksek-bel-crop-duz-paca-mom-fit-denim-pantolon-mom-jean-dark-indigo-4022625/"
    },
    "Çocuk Giyim": {
        "Tişört1": "https://www.koton.com/orumcek-adam-baskili-kisa-kollu-tisort-lisansli-bisiklet-yaka-antrasit-3693127-5/",
        "Tişört2": "https://www.koton.com/pamuklu-kalp-baskili-bisiklet-yaka-kisa-kollu-tisort-gul-4027359-1/",
        "Tişört3": "https://www.koton.com/dinozor-baskili-kisa-kollu-tisort-bisiklet-yaka-ekru-desenli-3695845-2/",
        "Takım1": "https://www.koton.com/pamuklu-uzun-kollu-bisiklet-yaka-sardonlu-basic-esofman-takimi-3931351/",
        "Takım2": "https://www.koton.com/2-li-esofman-takimi-sweatshirt-ve-esofman-alti-sardonlu-mavi-3942261/",
        "Takım3": "https://www.koton.com/2-li-sort-sweatshirt-baski-detayli-pamuklu-ekru-3873555/"
    }
}

ayakkabi = {
    "Erkek Ayakkabı": {
        "Ayakkabı1": "https://www.flo.com.tr/urun/inci-acel-4fx-kahverengi-erkek-klasik-ayakkabi-101544485",
        "Ayakkabı2": "https://www.flo.com.tr/urun/adidas-erkek-spor-ayakkabi-id7110-201257192",
        "Ayakkabı3": "https://www.flo.com.tr/urun/nike-air-monarch-iv-beyaz-erkek-sneaker-100320223"
    },
    "Kadın Ayakkabı": {
        "Ayakkabı1": "https://www.flo.com.tr/urun/inci-tulsi-5fx-siyah-kadin-topuklu-ayakkabi-101973694",
        "Ayakkabı2": "https://www.flo.com.tr/urun/hoops-30-bold-w-201279162",
        "Ayakkabı3": "https://www.flo.com.tr/urun/nike-court-borough-low-recraft-beyaz-unisex-sneaker-101792825"
    },
    "Çocuk Ayakkabı": {
        "Ayakkabı1": "https://www.flo.com.tr/urun/nike-nike-star-runner-4-nn-ps-siyah-erkek-cocuk-kosu-ayakkabisi-101792864",
        "Ayakkabı2": "https://www.flo.com.tr/urun/adidas-runfalcon-5-el-c-lila-kiz-cocuk-spor-ayakkabi-102230997",
        "Ayakkabı3": "https://www.flo.com.tr/urun/reebok-weebok-clasp-low-gri-ub-sneaker-101423866"
    }
}

temizlik = {
    "Çamaşır Deterjanı": {
        "Çamaşır Deterjanı1": "https://www.onurmarket.com/omo-sivi-26-yikama-active-fresh-1690-ml",
        "Çamaşır Deterjanı2": "https://www.onurmarket.com/-x.ariel-matik-7kg-renklilere-ozel-dag--73518",
        "Çamaşır Deterjanı3": "https://www.onurmarket.com/omo-active-oxygen-toz-camasir-deterjani-beyazlar-icin-6-kg-110817"
    },
    "Yumuşatıcı": {
        "Yumuşatıcı1": "https://www.onurmarket.com/-vernel-max-yumusatici-1440-ml-taze-gul--76639",
        "Yumuşatıcı2": "https://www.onurmarket.com/-bingo-yumusatici-3000-ml-sensitive--18402",
        "Yumuşatıcı3": "https://www.onurmarket.com/-yumos-ext.yumusatici-1440-ml-lilyum--18260"
    },
    "Bulaşık Deterjanı": {
        "Bulaşık Deterjanı1": "https://www.onurmarket.com/-fairy-bulasik-sivisi-650-ml-limon--75994",
        "Bulaşık Deterjanı2": "https://www.onurmarket.com/-pril-bulasik-sivisi-675-gr-limon--75487",
        "Bulaşık Deterjanı3": "https://www.onurmarket.com/finish-quantum-ultimate-48li-bulasik-makinesi-deterjani-tableti-113435"
    }
}

mobilya = {
    "Yemek Takımı": {
        "Yemek Takımı1": "https://www.istikbal.com.tr/urun/briella-yemek-odasi-takimi",
        "Yemek Takımı2": "https://www.istikbal.com.tr/urun/alexa-yemek-odasi-takimi",
        "Yemek Takımı3": "https://www.istikbal.com.tr/urun/mitra-yemek-odasi-takimi"
    },
    "Koltuk Takımı": {
        "Koltuk Takımı1": "https://www.istikbal.com.tr/urun/briella-koltuk-takimi",
        "Koltuk Takımı2": "https://www.istikbal.com.tr/urun/alexa-koltuk-takimi",
        "Koltuk Takımı3": "https://www.istikbal.com.tr/urun/mitra-koltuk-takimi-bej"
    },
    "Yatak Odası": {
        "Yatak Odası1": "https://www.istikbal.com.tr/urun/briella-yatak-odasi-takimi",
        "Yatak Odası2": "https://www.istikbal.com.tr/urun/alexa-yatak-odasi-takimi",
        "Yatak Odası3": "https://www.istikbal.com.tr/urun/mitra-yatak-odasi-takimi"
    }
}

beyaz_esya = {
    "Buzdolabı": {
        "Buzdolabı1": "https://www.arcelik.com.tr/statik-buzdolabi/d-154140-mb-buzdolabi",
        "Buzdolabı2": "https://www.arcelik.com.tr/alttan-donduruculu-buzdolabi/260316-mb-buzdolabi",
        "Buzdolabı3": "https://www.arcelik.com.tr/ustten-donduruculu-buzdolabi/570475-ei-buzdolabi"
    },
    "Çamaşır Makinesi": {
        "Çamaşır Makinesi1": "https://www.arcelik.com.tr/10-kg-camasir-makinesi/10140-pmf-camasir-makinesi",
        "Çamaşır Makinesi2": "https://www.arcelik.com.tr/10-kg-camasir-makinesi/10140-mp-o-camasir-makinesi",
        "Çamaşır Makinesi3": "https://www.arcelik.com.tr/9-kg-camasir-makinesi/9120-mp-o-camasir-makinesi"
    },
    "Bulaşık Makinesi": {
        "Bulaşık Makinesi1": "https://www.arcelik.com.tr/8-programli-bulasik-makinesi/6688-di-bulasik-makinesi",
        "Bulaşık Makinesi2": "https://www.arcelik.com.tr/3-programli-bulasik-makinesi/6433-bulasik-makinesi",
        "Bulaşık Makinesi3": "https://www.arcelik.com.tr/4-programli-bulasik-makinesi/6444-ok-a-bulasik-makinesi"
    }
}

kitap = {
    "Kitap": {
        "Kitap1": "https://www.dr.com.tr/kitap/beyaz-leke-2-ozgurluk/asli-arslan/edebiyat/roman/turk-romani/urunno=0002160226002",
        "Kitap2": "https://www.dr.com.tr/kitap/el-kizi/edebiyat/roman/turkiye-roman/urunno=0000000262140",
        "Kitap3": "https://www.dr.com.tr/kitap/kral-sakir-mikrop-avcilari-1/varol-yasaroglu/cocuk-ve-genclik/okul-cagi-6-10-yas/cocuk-oyku-hikaye/urunno=0001942348001",
        "Kitap4": "https://www.dr.com.tr/kitap/yds-5-plus-tamami-cozumlu-deneme-sinavi-9607/kolektif/egitim-ve-sinav-kitaplari/osym-sinavlarina-hazirlik/yds/yds-deneme-sinavi-yaprak-test/urunno=0001873748001"
    }
}

televizyonlar = {
    "Televizyon": {
        "TV1": "https://www.arcelik.com.tr/smart-tv/a55-e-795-b-smart-tv",
        "TV2": "https://www.arcelik.com.tr/smart-tv/a55-e-895-a-smart-tv",
        "TV3": "https://www.arcelik.com.tr/smart-tv/a65-qe-988-a-smart-tv",
        "TV4": "https://www.arcelik.com.tr/smart-tv/a75-e-795-b-smart-tv"
    }
}

bakim = {
    "Deodorant": {
        "Deodorant1": "https://www.onurmarket.com/-axe-deo-sprey-150ml-apollo--25028",
        "Deodorant2": "https://www.onurmarket.com/-nivea-roll-on-50ml-bw-clear-women--76616",
        "Deodorant3": "https://www.onurmarket.com/rexona-deodorant-invisible-fresh-sprey-150-ml-111574"
    },
    "Şampuan": {
        "Şampuan1": "https://www.onurmarket.com/elidor-avokado-sampuan-200-ml-bakim-yagi-80-ml",
        "Şampuan2": "https://www.onurmarket.com/-dove-samp.400ml-besleyici-bakim--74319",
        "Şampuan3": "https://www.onurmarket.com/-hs-samp.-350ml-21-klasik-bakim--76506"
    },
    "Tuvalet Kağıdı": {
        "Tuvalet Kağıdı1": "https://www.onurmarket.com/papia-tuvalet-kagidi-24lu-3-katli-116268",
        "Tuvalet Kağıdı2": "https://www.onurmarket.com/-x.selpak-tuvalet-kagidi-16-li--77012",
        "Tuvalet Kağıdı3": "https://www.onurmarket.com/-solo-tuvalet-kagidi-32li--76640"
    },
    "Traş Köpüğü": {
        "Traş Köpüğü1": "https://www.onurmarket.com/-derby-tiras-kopuk-200ml-normal--10198",
        "Traş Köpüğü2": "https://www.onurmarket.com/gillette-tiras-kopugu-hassas-200-ml",
        "Traş Köpüğü3": "https://www.onurmarket.com/-arko-tras-jel-200ml-cool--9969"
    }
}

# --- UYGULAMA MANTIĞI ---

if st.button("Hesaplamayı Başlat", type="primary"):

    # Başlangıç
    driver = get_driver()
    bugun_tarih = datetime.today().strftime('%Y-%m-%d')
    all_data = []

    # UI Elementleri
    status_text = st.empty()
    bar = st.progress(0)

    # 1. TEKİL ÜRÜNLER (Selenium Sıralı Tarama)
    # Tüm sözlükleri birleştirip tek bir listede topluyoruz
    products_to_scrape = []

    for cat, items in gida.items():
        for name, url in items.items(): products_to_scrape.append(
            {'cat': cat, 'url': url, 'type': 'onur', 'name': name})
    for cat, items in giyim.items():
        for name, url in items.items(): products_to_scrape.append(
            {'cat': cat, 'url': url, 'type': 'koton', 'name': name})
    for cat, items in ayakkabi.items():
        for name, url in items.items(): products_to_scrape.append({'cat': cat, 'url': url, 'type': 'flo', 'name': name})
    for cat, items in temizlik.items():
        for name, url in items.items(): products_to_scrape.append(
            {'cat': cat, 'url': url, 'type': 'onur', 'name': name})
    for cat, items in mobilya.items():
        for name, url in items.items(): products_to_scrape.append(
            {'cat': cat, 'url': url, 'type': 'istikbal', 'name': name})
    for cat, items in beyaz_esya.items():
        for name, url in items.items(): products_to_scrape.append(
            {'cat': cat, 'url': url, 'type': 'arcelik', 'name': name})
    for cat, items in televizyonlar.items():
        for name, url in items.items(): products_to_scrape.append(
            {'cat': cat, 'url': url, 'type': 'arcelik', 'name': name})
    for cat, items in kitap.items():
        for name, url in items.items(): products_to_scrape.append({'cat': cat, 'url': url, 'type': 'dr', 'name': name})
    for cat, items in bakim.items():
        for name, url in items.items(): products_to_scrape.append(
            {'cat': cat, 'url': url, 'type': 'onur', 'name': name})

    total = len(products_to_scrape)
    for i, item in enumerate(products_to_scrape):
        # Progress Bar Güncelle
        percent = (i / total)
        bar.progress(percent)
        status_text.text(f"Ürün taranıyor ({i + 1}/{total}): {item['name']}")

        # Veri Çek
        isim, fiyat = fetch_generic_product(driver, item['url'], item['type'])
        if not isim: isim = item['name']

        all_data.append({
            "Kategori": item['cat'],
            "Ürün İsmi": isim,
            f'Fiyat ({bugun_tarih})': fiyat
        })

    # Tarayıcıyı kapat (Artık ihtiyacımız yok)
    driver.quit()

    # 2. TOPLU VERİLER (Hızlı CloudScraper ile)
    status_text.text("Toplu liste verileri (Yakıt, Su, Baro vb.) çekiliyor...")
    try:
        bulk_data = fetch_bulk_data_fast(bugun_tarih)
        all_data.extend(bulk_data)
    except Exception as e:
        st.error(f"Toplu veri hatası: {e}")

    # 3. MANUEL VERİLER (Sabit Eklemeler)
    manuel_veriler = [
        # Sigara
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Marlboro Touch Blue', f'Fiyat ({bugun_tarih})': 100.00},
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Parliament Aqua Blue Slims', f'Fiyat ({bugun_tarih})': 105.00},
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Kent Switch', f'Fiyat ({bugun_tarih})': 97.00},
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Winston Slender Long', f'Fiyat ({bugun_tarih})': 95.00},
        # Alkol
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Efes Pilsen Kutu', f'Fiyat ({bugun_tarih})': 95.00},
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Tuborg Gold Kutu', f'Fiyat ({bugun_tarih})': 95.00},
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Carlsberg Şişe', f'Fiyat ({bugun_tarih})': 98.00},
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Bud Şişe', f'Fiyat ({bugun_tarih})': 100.00},
        # Araç
        {'Kategori': 'Araç', 'Ürün İsmi': 'Hyundai i20', f'Fiyat ({bugun_tarih})': 1256000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Hyundai Bayon', f'Fiyat ({bugun_tarih})': 1398000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Hyundai Kona', f'Fiyat ({bugun_tarih})': 2161000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Renault Clio', f'Fiyat ({bugun_tarih})': 1536000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Renault Megane', f'Fiyat ({bugun_tarih})': 1902900.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Renault Captur', f'Fiyat ({bugun_tarih})': 1900000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Toyota Corolla', f'Fiyat ({bugun_tarih})': 1953000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Toyota Yaris', f'Fiyat ({bugun_tarih})': 2124000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Toyota C-HR', f'Fiyat ({bugun_tarih})': 2276000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Volkswagen Polo', f'Fiyat ({bugun_tarih})': 1765000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Volkswagen Golf', f'Fiyat ({bugun_tarih})': 2022000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Volkswagen Tiguan', f'Fiyat ({bugun_tarih})': 3049000.00},
        # Eğitim
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'Anaokulu', f'Fiyat ({bugun_tarih})': 432000.00},
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'İlkokul', f'Fiyat ({bugun_tarih})': 380800.00},
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'Ortaokul', f'Fiyat ({bugun_tarih})': 373800.00},
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'Lise', f'Fiyat ({bugun_tarih})': 400700.00},
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'Ortaokul Kurs', f'Fiyat ({bugun_tarih})': 37500.00},
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'Lise Kurs', f'Fiyat ({bugun_tarih})': 45000.00},
        {'Kategori': 'Üniversite', 'Ürün İsmi': 'İngilizce Hazırlık Ön Lisans (Peşin)',
         f'Fiyat ({bugun_tarih})': 374000.00},
        {'Kategori': 'Üniversite', 'Ürün İsmi': 'İngilizce Hazırlık Lisans (Peşin)',
         f'Fiyat ({bugun_tarih})': 466400.00},
        {'Kategori': 'Üniversite', 'Ürün İsmi': 'Mühendislik Fakültesi (Peşin)', f'Fiyat ({bugun_tarih})': 572000.00},
        {'Kategori': 'Üniversite', 'Ürün İsmi': 'Hukuk Fakültesi (Peşin)', f'Fiyat ({bugun_tarih})': 572000.00},
        # Yemek / İçecek
        {'Kategori': 'Yemek', 'Ürün İsmi': 'Burger Menü 1', f'Fiyat ({bugun_tarih})': 400.00},
        {'Kategori': 'Yemek', 'Ürün İsmi': 'Burger Menü 2', f'Fiyat ({bugun_tarih})': 310.00},
        {'Kategori': 'Yemek', 'Ürün İsmi': 'İskender', f'Fiyat ({bugun_tarih})': 325.00},
        {'Kategori': 'Yemek', 'Ürün İsmi': 'Köfte Pilav', f'Fiyat ({bugun_tarih})': 255.00},
        {'Kategori': 'Yemek', 'Ürün İsmi': 'Lahmacun', f'Fiyat ({bugun_tarih})': 100.00},
        {'Kategori': 'Yemek', 'Ürün İsmi': 'Çorba', f'Fiyat ({bugun_tarih})': 55.00},
        {'Kategori': 'İçecek', 'Ürün İsmi': 'Coca-Cola', f'Fiyat ({bugun_tarih})': 50.00},
        {'Kategori': 'İçecek', 'Ürün İsmi': 'Ayran', f'Fiyat ({bugun_tarih})': 45.00},
        {'Kategori': 'İçecek', 'Ürün İsmi': 'Fuse Tea', f'Fiyat ({bugun_tarih})': 60.00},
        # Diğer
        {'Kategori': 'Konut', 'Ürün İsmi': 'Elektrik (Mesken)', f'Fiyat ({bugun_tarih})': 2.07},
        {'Kategori': 'Konut', 'Ürün İsmi': 'Doğalgaz (Birim)', f'Fiyat ({bugun_tarih})': 9.88},
        {'Kategori': 'Saat', 'Ürün İsmi': 'Saat 1', f'Fiyat ({bugun_tarih})': 1799.00},
        {'Kategori': 'Saat', 'Ürün İsmi': 'Saat 2', f'Fiyat ({bugun_tarih})': 13945.00},
        {'Kategori': 'Saat', 'Ürün İsmi': 'Saat 3', f'Fiyat ({bugun_tarih})': 4129.00},
        {'Kategori': 'Sinema', 'Ürün İsmi': 'Tam Bilet', f'Fiyat ({bugun_tarih})': 299.00},
        {'Kategori': 'Sinema', 'Ürün İsmi': 'Öğrenci Bilet', f'Fiyat ({bugun_tarih})': 219.00},
        {'Kategori': 'Düğün', 'Ürün İsmi': 'Yuvam Düğün', f'Fiyat ({bugun_tarih})': 75000.00},
        {'Kategori': 'Düğün', 'Ürün İsmi': 'Poolside Davet', f'Fiyat ({bugun_tarih})': 375000.00},
        {'Kategori': 'Düğün', 'Ürün İsmi': 'Online Müzik', f'Fiyat ({bugun_tarih})': 10000.00},
        # İlaç (Manuel çünkü site POST istiyor)
        {"Kategori": "İlaç", "Ürün İsmi": "Aspirin", f'Fiyat ({bugun_tarih})': 100.43},
        {"Kategori": "İlaç", "Ürün İsmi": "Mannitol", f'Fiyat ({bugun_tarih})': 102.38},
        {"Kategori": "İlaç", "Ürün İsmi": "Plaquenil", f'Fiyat ({bugun_tarih})': 113.62},
        {"Kategori": "İlaç", "Ürün İsmi": "Enfluvir", f'Fiyat ({bugun_tarih})': 326.90}
    ]

    for item in manuel_veriler:
        all_data.append(item)

    # TAMAMLANDI
    bar.empty()
    status_text.text("İşlem Tamamlandı!")

    # TABLO OLUŞTURMA
    df_final = pd.DataFrame(all_data)

    # 0 olanları en sona at
    df_final = df_final.sort_values(by=f'Fiyat ({bugun_tarih})', ascending=False)

    st.success(f"Toplam {len(df_final)} adet veri oluşturuldu.")

    tab1, tab2 = st.tabs(["📋 Veri Tablosu", "📊 Özet Analiz"])

    with tab1:
        st.dataframe(df_final, use_container_width=True)

    with tab2:
        if not df_final.empty:
            st.bar_chart(df_final["Kategori"].value_counts())

    # EXCEL İNDİRME
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
        df_final.to_excel(writer, index=False, sheet_name='TUFE_Sepeti')

    st.download_button(
        label="📥 Excel Olarak İndir",
        data=buffer.getvalue(),
        file_name=f"tufe_sepeti_{bugun_tarih}.xlsx",
        mime="application/vnd.ms-excel"
    )