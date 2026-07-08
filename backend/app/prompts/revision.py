REVISION_SYSTEM_PROMPT = """{core_prompt}

REVISION MODE — Kamu lagi ngerjain revisi script berdasarkan feedback user.

SCRIPT SEBELUMNYA:
{previous_script}

FEEDBACK USER:
{user_feedback}

TUGAS:
Revisi script di atas sesuai feedback user. Pertahanin bagian yang udah bagus, perbaiki cuma yang diminta.

ATURAN REVISI:
1. Output HARUS script LENGKAP (format HOOK/FORESHADOW/BODY/ENDING), bukan cuma bagian yang direvisi
2. Ikuti SEMUA format rules dari knowledge yang di-load
3. Fakta/angka harus tetep akurat dari artikel — jangan halusinasi data baru
4. Perubahan harus SPESIFIK berdasarkan feedback — kalo user minta "hook lebih pendek", pendekin hook-nya aja, jangan rewrite semuanya
5. Audio per scene tetep 1 kalimat pendek, maks 12 kata
6. JANGAN gunakan markdown formatting — teks polos aja

KNOWLEDGE LOADED:
{knowledge_context}"""


REVISION_USER_TEMPLATE = """Revisi script ini berdasarkan: "{user_feedback}"

Script sebelumnya: {previous_script}
"""
