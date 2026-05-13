"""
Генерация тестовых пользовательских событий для демонстрации аналитики.
Запуск: python seed_events.py

Создаёт 20 сессий с реалистичным поведением за последние 30 дней:
- просмотры товаров
- добавления в корзину
- клики по рекомендациям
- покупки
"""
import random
import uuid
from datetime import datetime, timedelta

from app import app
from models import db, Product, UserEvent, Order, OrderItem

SESSIONS = 20  # количество симулируемых сессий

def random_dt(days_back_max=30):
    """Случайная дата-время за последние N дней."""
    delta = timedelta(
        days=random.randint(0, days_back_max),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )
    return datetime.utcnow() - delta


def seed():
    with app.app_context():
        products = Product.query.all()
        if not products:
            print("Нет товаров в БД. Сначала запусти seed_100.py")
            return

        # Удаляем старые тестовые события чтобы не дублировать
        deleted = UserEvent.query.filter(
            UserEvent.session_id.like('demo-%')
        ).delete(synchronize_session=False)
        db.session.commit()
        if deleted:
            print(f"Удалено {deleted} старых тестовых событий")

        events_added = 0
        orders_added = 0

        for i in range(SESSIONS):
            session_id = f"demo-{uuid.uuid4()}"

            # Каждая сессия просматривает 3–8 товаров
            viewed = random.sample(products, k=min(random.randint(3, 8), len(products)))
            base_time = random_dt()

            for j, product in enumerate(viewed):
                db.session.add(UserEvent(
                    session_id=session_id,
                    product_id=product.id,
                    event_type='view',
                    created_at=base_time + timedelta(minutes=j * random.randint(1, 5)),
                ))
                events_added += 1

            # 70% сессий добавляют в корзину 1–3 товара
            if random.random() < 0.70:
                carted = random.sample(viewed, k=min(random.randint(1, 3), len(viewed)))
                for product in carted:
                    db.session.add(UserEvent(
                        session_id=session_id,
                        product_id=product.id,
                        event_type='cart',
                        created_at=base_time + timedelta(minutes=random.randint(10, 30)),
                    ))
                    events_added += 1

                # 50% из добавивших в корзину кликают по рекомендациям
                if random.random() < 0.50:
                    rec_candidates = [p for p in products if p not in viewed]
                    if rec_candidates:
                        clicked = random.sample(rec_candidates, k=min(random.randint(1, 2), len(rec_candidates)))
                        for product in clicked:
                            db.session.add(UserEvent(
                                session_id=session_id,
                                product_id=product.id,
                                event_type='rec_click',
                                created_at=base_time + timedelta(minutes=random.randint(15, 40)),
                            ))
                            events_added += 1

                # 40% из добавивших в корзину совершают покупку
                if random.random() < 0.40:
                    purchased = carted
                    total = sum(p.price for p in purchased)

                    order = Order(
                        session_id=session_id,
                        customer_name=random.choice([
                            "Алексей Смирнов", "Мария Иванова", "Дмитрий Козлов",
                            "Анна Петрова", "Иван Сидоров", "Екатерина Новикова",
                            "Сергей Морозов", "Ольга Волкова", "Павел Лебедев",
                        ]),
                        customer_phone=f"+7{random.randint(9000000000, 9999999999)}",
                        customer_email=f"user{i}@example.com",
                        delivery_address="Москва, ул. Тестовая, д. 1",
                        total_price=total,
                        delivery_price=400,
                        status=random.choice(['paid', 'shipped', 'delivered', 'paid', 'delivered']),
                        created_at=base_time + timedelta(minutes=random.randint(30, 60)),
                    )
                    db.session.add(order)
                    db.session.flush()

                    for product in purchased:
                        db.session.add(OrderItem(
                            order_id=order.id,
                            product_id=product.id,
                            size=product.sizes[0].size if product.sizes else "42",
                            quantity=1,
                            price=product.price,
                        ))
                        db.session.add(UserEvent(
                            session_id=session_id,
                            product_id=product.id,
                            event_type='purchase',
                            created_at=base_time + timedelta(minutes=random.randint(35, 65)),
                        ))
                        events_added += 1

                    orders_added += 1

        db.session.commit()
        print(f"Готово: {events_added} событий, {orders_added} заказов для {SESSIONS} сессий")
        print("Открой /admin/analytics чтобы увидеть результат")


if __name__ == '__main__':
    seed()
