from app.prompts.core import CORE_PROMPT

SCRIPT_SYSTEM_PROMPT_TEMPLATE = """{core_prompt}

---

KNOWLEDGE LOADED FOR THIS TASK:
{knowledge_context}"""


SCRIPT_USER_TEMPLATE = """Buat script TikTok scene-by-scene dari artikel berita ini.

JUDUL: {title}

ISI ARTIKEL:
{content}

PENTING — TUJUAN UTAMA SCRIPT INI:
Bikin orang NONTON DARI AWAL SAMPAI AKHIR tanpa skip. Setiap scene harus bikin penasaran "scene selanjutnya apa?"

INSTRUKSI:
1. TIDAK ADA batasan jumlah scene. Bikin sebanyak yang lo butuh untuk durasi 40-70 detik.
2. HOOK (3-5 scene): ambil data paling shocking, taruh di depan. Bikin orang berhenti scroll.
3. FORESHADOW (1-2 scene): buka curiosity gap. Janjiin sesuatu yang bakal diungkap nanti.
4. BODY (sebanyak yang perlu): reveal data satu per satu. Stack dari kecil ke besar. Setiap scene = 1 fakta baru. Bikin emotional roller coaster — jangan datar.
5. ENDING (1-2 scene): deliver janji hook. CTA spesifik atau Result impactful.
6. AUDIO PER SCENE: 1 kalimat pendek, maks 12 kata. Lo baca dalam 3-4 detik. Singkat. Pukul. Kalau lebih panjang → pecah jadi 2 scene.
7. Setiap scene adalah 1 potongan yang lo baca dalam 1 tarikan napas. Kayak teleprompter. BUKAN paragraph.

Generate script sekarang:"""
