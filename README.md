# Work3D — Interactive 3D Product Viewers

**خدمة لإنشاء عروض منتجات ثلاثية الأبعاد تفاعلية للمتاجر الإلكترونية: يستكشف الزبون المنتج من زوايا مختلفة ويجرّب ألوانه داخل المتصفح.**

A service for creating interactive 3D product presentations for online stores: shoppers explore a product from different angles and try its colours in the browser.

> **الحالة / Status:** نموذج أولي قيد التطوير · Early prototype

## ما يعمل الآن · What works today

- مثال أباجورة: تدوير أفقي وعمودي باللمس أو الفأرة، وثلاثة ألوان للغطاء، وفتح القطعة.
- Lamp example: drag to rotate, three shade colours, open/close.

## التشغيل · Run the example

المتطلبات · Requirements: Python 3 and a C++17 compiler.

```bash
mkdir lamp
cp -r skill/. lamp/
cp example/* lamp/
cd lamp
python3 build.py
python3 -m http.server 8000
```

ثم افتح المنفذ `8000` · Then open port `8000`.

## المحتويات · Structure

| المسار | الوصف |
| --- | --- |
| `example/` | مثال الأباجورة · lamp example |
| `skill/` | المحرّك والتعليمات · engine and instructions |
| `PROJECT_STATUS.md` | حالة المشروع · project status |
| `UPSTREAM_README.md` | التعريف الأصلي · original README |

## المصدر والترخيص · Credits and licence

This project is a fork of [Pythonation/saql-3d-stores](https://github.com/Pythonation/saql-3d-stores). The SAQL engine and skill are the work of Pythonation (Python Arabic Community), released under the [MIT License](LICENSE).

هذا المشروع متفرع من عمل Pythonation، وهم أصحاب محرّك «صَقْل» الأصلي.
