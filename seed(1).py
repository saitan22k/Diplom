"""
Скрипт для заполнения БД тестовыми товарами с реальными фото.
Запуск: python seed.py
"""
from app import app
from models import db, Product, Size, Photo

PRODUCTS = [
    # Одежда (cat=0)
    dict(manufacturer="Nike", model="Tech Fleece Hoodie", article_number="CU4489-010",
         description="Лёгкая флисовая толстовка с капюшоном. Идеально для прохладной погоды.",
         price=8900, crossed_out_price=12000, product_cat=0,
         sizes=["XS","S","M","L","XL","XXL"],
         image_url="https://images.unsplash.com/photo-1556821840-3a63f15732ce?w=600&q=80"),
    dict(manufacturer="Supreme", model="Box Logo Hoodie", article_number="SUP-BLH-001",
         description="Культовая толстовка с логотипом Supreme. Streetwear икона.",
         price=24900, crossed_out_price=32000, product_cat=0,
         sizes=["S","M","L","XL"],
         image_url="https://images.unsplash.com/photo-1509942774463-acf339cf87d5?w=600&q=80"),
    dict(manufacturer="Stone Island", model="Nylon Metal Jacket", article_number="SI-791571354",
         description="Культовая куртка из нейлон-металла с фирменным патчем на рукаве.",
         price=45000, crossed_out_price=58000, product_cat=0,
         sizes=["S","M","L","XL"],
         image_url="https://images.unsplash.com/photo-1551028719-00167b16eac5?w=600&q=80"),
    dict(manufacturer="Essentials", model="Fear of God Hoodie", article_number="FOG-ESS-224",
         description="Оверсайз толстовка из плотного хлопка. Минималистичный дизайн.",
         price=12500, crossed_out_price=16000, product_cat=0,
         sizes=["XS","S","M","L","XL"],
         image_url="https://images.unsplash.com/photo-1614975059251-992f11792b9f?w=600&q=80"),
    dict(manufacturer="Carhartt", model="WIP Chase Sweat", article_number="I026383",
         description="Классический свитшот Carhartt WIP с вышитым логотипом.",
         price=7800, crossed_out_price=9500, product_cat=0,
         sizes=["S","M","L","XL","XXL"],
         image_url="https://images.unsplash.com/photo-1572635196237-14b3f281503f?w=600&q=80"),
    dict(manufacturer="Stussy", model="8 Ball Tee", article_number="STU-8BT-BLK",
         description="Хлопковая футболка с принтом 8-ball. Классика уличной культуры.",
         price=4500, crossed_out_price=6000, product_cat=0,
         sizes=["XS","S","M","L","XL"],
         image_url="https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?w=600&q=80"),
    dict(manufacturer="Palace", model="Tri-Ferg Tee", article_number="PAL-TFT-WHT",
         description="Фирменная футболка Palace с логотипом tri-ferg.",
         price=5900, crossed_out_price=7500, product_cat=0,
         sizes=["S","M","L","XL"],
         image_url="https://images.unsplash.com/photo-1503341504253-dff4815485f1?w=600&q=80"),
    # Обувь (cat=1)
    dict(manufacturer="Nike", model="Air Force 1 Low White", article_number="315122-111",
         description="Легендарные кроссовки Nike Air Force 1 в классическом белом цвете.",
         price=11000, crossed_out_price=14000, product_cat=1,
         sizes=["38","39","40","41","42","43","44","45"],
         image_url="https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600&q=80"),
    dict(manufacturer="Nike", model="Dunk Low Panda", article_number="DD1391-100",
         description="Культовые Dunk Low в чёрно-белой расцветке Panda.",
         price=14500, crossed_out_price=18000, product_cat=1,
         sizes=["38","39","40","41","42","43","44"],
         image_url="https://images.unsplash.com/photo-1606107557195-0e29a4b5b4aa?w=600&q=80"),
    dict(manufacturer="Adidas", model="Yeezy Boost 350 V2 Zebra", article_number="CP9654",
         description="Yeezy 350 V2 в культовой расцветке Zebra с Boost-подошвой.",
         price=32000, crossed_out_price=42000, product_cat=1,
         sizes=["39","40","41","42","43","44","45"],
         image_url="https://images.unsplash.com/photo-1608231387042-66d1773070a5?w=600&q=80"),
    dict(manufacturer="New Balance", model="990v5 Grey", article_number="M990GL5",
         description="Легендарная модель New Balance 990v5 в сером цвете. Made in USA.",
         price=19500, crossed_out_price=24000, product_cat=1,
         sizes=["39","40","41","42","43","44","45"],
         image_url="https://images.unsplash.com/photo-1539185441755-769473a23570?w=600&q=80"),
    dict(manufacturer="Jordan", model="Air Jordan 1 High OG Chicago", article_number="555088-101",
         description="Оригинальная расцветка Chicago. Самая культовая модель Air Jordan.",
         price=38000, crossed_out_price=50000, product_cat=1,
         sizes=["40","41","42","43","44","45"],
         image_url="https://images.unsplash.com/photo-1575537302964-96cd47c06b1b?w=600&q=80"),
    dict(manufacturer="Asics", model="Gel-Kayano 14 Cream", article_number="1201A019-101",
         description="Ретро-силуэт Gel-Kayano 14 в кремовом цвете. Тренд сезона.",
         price=13500, crossed_out_price=17000, product_cat=1,
         sizes=["38","39","40","41","42","43","44"],
         image_url="https://images.unsplash.com/photo-1584735175315-9d5df23860e6?w=600&q=80"),
    dict(manufacturer="Adidas", model="Samba OG Black", article_number="B75807",
         description="Классические Adidas Samba OG в чёрном цвете. Вечная классика.",
         price=9500, crossed_out_price=12000, product_cat=1,
         sizes=["38","39","40","41","42","43","44","45"],
         image_url="https://images.unsplash.com/photo-1560769629-975ec94e6a86?w=600&q=80"),
    # Аксессуары (cat=2)
    dict(manufacturer="Supreme", model="Box Logo Cap Black", article_number="SUP-CAP-BLK",
         description="Бейсболка Supreme с вышитым Box Logo. Самый узнаваемый головной убор стритвира.",
         price=8500, crossed_out_price=11000, product_cat=2,
         sizes=["One Size"],
         image_url="https://images.unsplash.com/photo-1588850561407-ed78c282e89b?w=600&q=80"),
    dict(manufacturer="Gucci", model="GG Canvas Belt", article_number="GUC-BELT-001",
         description="Кожаный ремень Gucci с фирменной пряжкой GG. Натуральная кожа.",
         price=35000, crossed_out_price=45000, product_cat=2,
         sizes=["80cm","85cm","90cm","95cm","100cm"],
         image_url="https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=600&q=80"),
    dict(manufacturer="Louis Vuitton", model="Monogram Cap", article_number="LV-CAP-MON",
         description="Бейсболка Louis Vuitton с монограммным принтом.",
         price=42000, crossed_out_price=55000, product_cat=2,
         sizes=["One Size"],
         image_url="https://images.unsplash.com/photo-1521369909029-2afed882baee?w=600&q=80"),
    dict(manufacturer="Nike", model="Tech Fleece Backpack", article_number="BA5771-010",
         description="Рюкзак Nike Tech Fleece. Вместительный и стильный для городской жизни.",
         price=6500, crossed_out_price=8500, product_cat=2,
         sizes=["One Size"],
         image_url="https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=600&q=80"),
    dict(manufacturer="Carhartt", model="WIP Watch Hat", article_number="I020222",
         description="Классическая шапка-бини Carhartt WIP. Плотная вязка рибана.",
         price=3500, crossed_out_price=4500, product_cat=2,
         sizes=["One Size"],
         image_url="https://images.unsplash.com/photo-1576871337622-98d48d1cf531?w=600&q=80"),
]

def seed():
    with app.app_context():
        existing = Product.query.count()
        if existing > 0:
            print(f"В БД уже есть {existing} товаров. Сначала очисти БД.")
            return
        for data in PRODUCTS:
            product = Product(
                manufacturer=data["manufacturer"],
                model=data["model"],
                article_number=data["article_number"],
                description=data["description"],
                price=data["price"],
                crossed_out_price=data["crossed_out_price"],
                product_cat=data["product_cat"],
                image_url=data["image_url"],
            )
            db.session.add(product)
            db.session.flush()
            for size_val in data["sizes"]:
                db.session.add(Size(size=size_val, product_id=product.id))
            db.session.add(Photo(filename=data["image_url"], product_id=product.id))
        db.session.commit()
        print(f"✅ Добавлено {len(PRODUCTS)} товаров с фото!")

if __name__ == "__main__":
    seed()
