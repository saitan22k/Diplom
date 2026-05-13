from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from flask_bcrypt import Bcrypt

db = SQLAlchemy()
bcrypt = Bcrypt()


# ─────────────────────────────────────────────
#  Пользователь (покупатель)
# ─────────────────────────────────────────────
class User(UserMixin, db.Model):
    __tablename__ = 'user'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    image_url = db.Column(db.String(500), nullable=True)

    orders = db.relationship('Order', backref='user', lazy=True)
    events = db.relationship('UserEvent', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'


# ─────────────────────────────────────────────
#  Товар
# ─────────────────────────────────────────────
class Product(db.Model):
    __tablename__ = 'product'

    id = db.Column(db.Integer, primary_key=True)
    manufacturer = db.Column(db.String(100), nullable=False)
    model = db.Column(db.String(100), nullable=False)
    article_number = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)           # Новое поле — описание
    price = db.Column(db.Float, nullable=False)
    crossed_out_price = db.Column(db.Float, nullable=False)
    product_cat = db.Column(db.Integer, nullable=False, server_default='0')
    # 0 = Одежда, 1 = Обувь, 2 = Аксессуары
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    image_url = db.Column(db.String(500), nullable=True)

    photos = db.relationship('Photo', backref='product', lazy=True, cascade='all, delete-orphan')
    sizes = db.relationship('Size', backref='product', lazy=True, cascade='all, delete-orphan')

    @property
    def category_name(self):
        names = {0: 'Одежда', 1: 'Обувь', 2: 'Аксессуары'}
        return names.get(self.product_cat, 'Неизвестно')

    def to_dict(self):
        """Для передачи в LLM-агент"""
        return {
            'id': self.id,
            'manufacturer': self.manufacturer,
            'model': self.model,
            'category': self.category_name,
            'price': self.price,
            'description': self.description or '',
        }

    def __repr__(self):
        return f'<Product {self.manufacturer} {self.model}>'


# ─────────────────────────────────────────────
#  Фото товара
# ─────────────────────────────────────────────
class Photo(db.Model):
    __tablename__ = 'photo'

    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(100), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)


# ─────────────────────────────────────────────
#  Размер товара
# ─────────────────────────────────────────────
class Size(db.Model):
    __tablename__ = 'size'

    id = db.Column(db.Integer, primary_key=True)
    size = db.Column(db.String(100), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)


# ─────────────────────────────────────────────
#  Корзина (анонимная, по session_id)
# ─────────────────────────────────────────────
class Cart(db.Model):
    __tablename__ = 'cart'

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(50), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    size = db.Column(db.String(100), nullable=False)
    added_at = db.Column(db.DateTime, default=datetime.utcnow)

    product = db.relationship('Product', lazy=True)


# ─────────────────────────────────────────────
#  Заказ
# ─────────────────────────────────────────────
class Order(db.Model):
    __tablename__ = 'order'

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(50), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)  # null если анонимный

    # Контакт покупателя
    customer_name = db.Column(db.String(200), nullable=False)
    customer_phone = db.Column(db.String(50), nullable=False)
    customer_email = db.Column(db.String(120), nullable=True)
    delivery_address = db.Column(db.Text, nullable=True)

    # Статус: new / paid / shipped / delivered / cancelled
    status = db.Column(db.String(30), nullable=False, default='new')

    total_price = db.Column(db.Float, nullable=False)
    delivery_price = db.Column(db.Float, nullable=False, default=400.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    image_url = db.Column(db.String(500), nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')

    @property
    def status_display(self):
        labels = {
            'new': '🆕 Новый',
            'paid': '✅ Оплачен',
            'shipped': '📦 Отправлен',
            'delivered': '🏠 Доставлен',
            'cancelled': '❌ Отменён',
        }
        return labels.get(self.status, self.status)

    def __repr__(self):
        return f'<Order #{self.id} {self.status}>'


class OrderItem(db.Model):
    __tablename__ = 'order_item'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    size = db.Column(db.String(100), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    price = db.Column(db.Float, nullable=False)  # Цена на момент заказа

    product = db.relationship('Product', lazy=True)


# ─────────────────────────────────────────────
#  Чек оплаты
# ─────────────────────────────────────────────
class Receipt(db.Model):
    __tablename__ = 'receipt'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False, unique=True)
    filename = db.Column(db.String(200), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    order = db.relationship('Order', backref=db.backref('receipt', uselist=False))


# ─────────────────────────────────────────────
#  Поведение пользователя (для ИИ-агента)
# ─────────────────────────────────────────────
class UserEvent(db.Model):
    """
    Логируем каждое действие пользователя.
    Это основа для рекомендательного агента.

    event_type:
        'view'     — открыл страницу товара
        'cart'     — добавил в корзину
        'purchase' — оформил заказ
    """
    __tablename__ = 'user_event'

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(50), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    event_type = db.Column(db.String(20), nullable=False)  # view / cart / purchase
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    product = db.relationship('Product', lazy=True)

    def __repr__(self):
        return f'<UserEvent {self.event_type} product={self.product_id} session={self.session_id[:8]}>'


# ─────────────────────────────────────────────
#  Отзывы покупателей
# ─────────────────────────────────────────────
class Review(db.Model):
    __tablename__ = 'review'

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    session_id = db.Column(db.String(50), nullable=True)
    author_name = db.Column(db.String(100), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1–5
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    product = db.relationship('Product', backref=db.backref('reviews', lazy=True, cascade='all, delete-orphan'))

    def __repr__(self):
        return f'<Review product={self.product_id} rating={self.rating}>'
