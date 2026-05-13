"""
Создаёт тестовых пользователей и привязывает к ним заказы из БД.
Запуск: python seed_users.py
"""
from app import app
from models import db, User, Order

USERS = [
    {'username': 'alexey_k',    'email': 'alexey@example.com',   'password': 'test1234'},
    {'username': 'maria_s',     'email': 'maria@example.com',    'password': 'test1234'},
    {'username': 'dmitry_v',    'email': 'dmitry@example.com',   'password': 'test1234'},
    {'username': 'anna_p',      'email': 'anna@example.com',     'password': 'test1234'},
    {'username': 'sergey_m',    'email': 'sergey@example.com',   'password': 'test1234'},
]


def seed():
    with app.app_context():
        existing = User.query.filter_by(is_admin=False).count()
        if existing > 0:
            print(f'Уже есть {existing} обычных пользователей. Пересоздать? (y/n): ', end='')
            if input().strip().lower() != 'y':
                print('Отменено.')
                return
            User.query.filter_by(is_admin=False).delete()
            db.session.commit()

        created = []
        for u in USERS:
            user = User(username=u['username'], email=u['email'])
            user.set_password(u['password'])
            db.session.add(user)
            created.append(user)

        db.session.flush()  # получаем id до commit

        # Привязываем существующие заказы к первым двум пользователям
        orders = Order.query.filter_by(user_id=None).order_by(Order.id).limit(10).all()
        for i, order in enumerate(orders):
            order.user_id = created[i % 2].id

        db.session.commit()

        print(f'\nСоздано {len(created)} пользователей:')
        print(f'{"Логин":<20} {"Email":<28} {"Пароль"}')
        print('-' * 60)
        for u in USERS:
            print(f'{u["username"]:<20} {u["email"]:<28} {u["password"]}')
        print(f'\nПривязано {len(orders)} заказов к первым двум пользователям.')


if __name__ == '__main__':
    seed()
