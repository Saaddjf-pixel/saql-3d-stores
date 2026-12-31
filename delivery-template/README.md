# قالب تسليم صَقْل

## التشغيل لمنتج جديد (كل الأوامر من مجلد المستودع)
1. جهّز المنتج في مجلد فيه `product.cpp` و`views.json` (فيه عرض اسمه `hero`).
2. انسخ القالب: `cp delivery-template/client.example.json delivery-template/clients/NAME.json`
3. املأ: `slug` (أحرف إنجليزية صغيرة وأرقام و-)، `product_dir`، `product_name`، ثم `groups`.
4. شغّل: `python3 -B delivery-template/make_delivery.py delivery-template/clients/NAME.json`

الناتج: `client-delivery/SLUG/` و`client-delivery/SLUG.zip`.

## شكل مجموعة الألوان
    "groups": [ {"label": "لون الهيكل", "parts": ["leg*", "handle"],
                 "choices": [ {"name": "أبيض", "color": "#F1EFEA"} ]} ]

`parts` أسماء الأجزاء في `product.cpp`، والنجمة تعني «كل ما يبدأ بهذا». إن أخطأت الاسم تعرض الأداة الأسماء الموجودة.
أول لون في كل مجموعة هو الافتراضي. أمثلة كاملة في `tests/`.

## حقول اختيارية
`client_name`، `description`، `main_image`، `public_url` (https)، `contact` (phone, whatsapp, email, website, instagram)،
`logo` مع `"logo_permission": true`، `front_yaw` (زاوية الواجهة)، `exposure` (السطوع)، `motion_label`.
مسارات الصور نسبية إلى مجلد ملف الإعداد.

## بعد النشر
أضف `public_url` وأعد التشغيل ليُنتج رمز QR ويوضع الرابط في كود التضمين.
إن تعذر على الأداة فتح الرابط وفتحته أنت بنفسك، أضف `--url-checked`.

## المتطلبات
- أساسية: Python 3 ومترجم C++17.
- للصور والفيديو: Playwright مع Chromium، وffmpeg. وبدونها تُنتج الحزمة مع ملف يقول إنها لم تُنتج. `--no-media` يتخطاها.
- لرمز QR: مكتبة OpenCV.

## الاختبار
`python3 -B delivery-template/test_delivery.py` (يعيد بناء حزمتي العرض `organizer-demo` و`lamp-demo`).

## تنبيهات
- ملفات العملاء في `clients/` و`client-delivery/` مستثناة من Git. لا تضفها قسراً، فالمستودع المتفرع عام.
- الحزمة لا تحوي كود بناء المجسم، لكن صفحة العرض تحوي شبكة المجسم نفسها، ويستطيع خبير استخراجها.
