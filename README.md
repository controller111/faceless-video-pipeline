# Faceless Video Pipeline

قالب إنتاج فيديوهات مؤتمت بدون وجه، بتكلفة صفر: نص عربي ← فويس أوفر (edge-tts) + ترجمة متزامنة (SRT) ← مونتاج تلقائي بمقاطع مجانية (Pexels/Pixabay) ← فيديو نهائي. القالب يتكرر لكل قناة عن طريق نسخة جديدة من `config.json`.

## هيكل المستودع

```
├── config.json          # إعدادات القناة: الصوت، الألوان، النيتش، الدقة
├── inputs/              # نصوص السكريبت (ملف نصي لكل فيديو)
├── src/
│   ├── generate_voiceover.py  # نص ← voiceover.mp3 + subtitles.srt
│   ├── fetch_footage.py       # جلب مقاطع مجانية من Pexels/Pixabay (أو مجلد محلي)
│   └── assemble_video.py      # مونتاج تلقائي: مقاطع + صوت + ترجمة ← final.mp4
├── assets/              # مقاطع محلية + موسيقى خلفية اختيارية (music.mp3)
├── output/              # المخرجات (mp3 / srt / mp4)
└── .github/workflows/   # تشغيل كامل مجانًا على GitHub Actions
```

## التشغيل محليًا

```bash
pip install -r requirements.txt

# 1) اكتب السكريبت في inputs/script.txt ثم:
python src/generate_voiceover.py --script inputs/script.txt

# 2) جلب مقاطع مجانية (يحتاج مفتاح Pexels مجاني في متغير PEXELS_API_KEY)
#    بدون مفتاح: ضع مقاطعك في assets/footage/ وسيستخدمها تلقائيًا
python src/fetch_footage.py

# 3) المونتاج
python src/assemble_video.py
# الناتج: output/final.mp4 و output/final_subtitled.mp4 (إن كانت burn_subtitles=true)
```

## التشغيل على GitHub Actions (بدون جهاز)

1. احصل على مفتاح Pexels مجاني من https://www.pexels.com/api/ وأضفه في
   Settings → Secrets and variables → Actions باسم `PEXELS_API_KEY` (اختياري).
2. عدّل `inputs/script.txt` بالسكريبت الجديد.
3. من تبويب Actions شغّل workflow باسم `build-video`.
4. حمّل الفيديو النهائي من Artifacts بعد انتهاء التشغيل.

## تكرار القالب لقناة جديدة

انسخ المستودع، وغيّر في `config.json` فقط:

| الحقل | معناه |
|---|---|
| `voice` | صوت edge-tts (الافتراضي `en-US-AndrewNeural` للإنجليزية؛ للعربية `ar-EG-ShakirNeural`) |
| `accent_color` | لون الترجمة والعناوين |
| `niche` / `footage_keywords` | النيتش وكلمات البحث عن المقاطع |
| `resolution` | 1920×1080 للفيديو الطويل، 1080×1920 للقصير |
| `burn_subtitles` | حرق الترجمة داخل الفيديو أو إبقاؤها ملفًا منفصلًا |

## ملاحظات

- edge-tts مجاني ويعمل بدون مفتاح، بأصوات إنجليزية وعربية كثيرة (القائمة: `edge-tts --list-voices`).
- مقاطع Pexels وPixabay مرخصة للاستخدام التجاري بدون إسناد.
- GitHub Actions مجاني: 2000 دقيقة شهريًا للمستودعات الخاصة، وغير محدود للعامة.
