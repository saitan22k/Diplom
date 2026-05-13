import json
import logging
import os
import uuid
from datetime import timedelta
from datetime import datetime
from logging.handlers import RotatingFileHandler

from dotenv import load_dotenv
from flask import (Flask, abort, flash, jsonify, make_response, redirect,
                   render_template, request, url_for)
from flask_bootstrap import Bootstrap
from flask_cors import CORS
from flask_login import (LoginManager, current_user, login_required,
                         login_user, logout_user)
from flask_migrate import Migrate
from werkzeug.utils import secure_filename

from forms import LoginUserForm, OrderForm, ProductForm, RegisterForm
from models import Cart, Order, OrderItem, Photo, Product, Receipt, Review, Size, User, UserEvent, db, bcrypt
from recommender import get_recommendations

# ─────────────────────────────────────────────
#  Конфигурация
# ─────────────────────────────────────────────
load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'fallback-dev-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///db.sqlite3')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(app.root_path, 'static/photos')
app.config['WTF_CSRF_ENABLED'] = True

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Логирование в файл (ротация 5 МБ, 3 резервных копии)
logs_dir = os.path.join(app.root_path, 'logs')
os.makedirs(logs_dir, exist_ok=True)
file_handler = RotatingFileHandler(
    os.path.join(logs_dir, 'app.log'),
    maxBytes=5 * 1024 * 1024,
    backupCount=3,
    encoding='utf-8',
)
file_handler.setFormatter(logging.Formatter(
    '%(asctime)s [%(levelname)s] %(message)s'
))
file_handler.setLevel(logging.INFO)
app.logger.addHandler(file_handler)
app.logger.setLevel(logging.INFO)
app.logger.info('Приложение запущено')

Bootstrap(app)
CORS(app)
db.init_app(app)
bcrypt.init_app(app)
migrate = Migrate(app, db)

login_manager = LoginManager(app)
login_manager.login_view = 'login'


# ─────────────────────────────────────────────
#  Вспомогательные функции
# ─────────────────────────────────────────────
def get_or_create_session_id():
    session_id = request.cookies.get('session_id')
    if not session_id:
        session_id = str(uuid.uuid4())
    return session_id


def get_cart_grouped(session_id):
    cart_items = Cart.query.filter_by(session_id=session_id).all()
    grouped = {}
    for item in cart_items:
        key = (item.product_id, item.size)
        if key not in grouped:
            product = db.session.get(Product, item.product_id)
            if not product:
                continue
            grouped[key] = {
                'product': product,
                'size': item.size,
                'quantity': 0,
                'sum': 0
            }
        grouped[key]['quantity'] += 1
        grouped[key]['sum'] += grouped[key]['product'].price
    return list(grouped.values())


def admin_required(f):
    """Декоратор: доступ только для администраторов."""
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return f(*args, **kwargs)
    return decorated


def log_event(session_id, product_id, event_type):
    """Логируем поведение пользователя для рекомендательного агента"""
    event = UserEvent(
        session_id=session_id,
        product_id=product_id,
        event_type=event_type,
        user_id=current_user.id if current_user.is_authenticated else None
    )
    db.session.add(event)
    db.session.commit()


def build_product_query(request_args):
    """Общая логика фильтрации товаров — используется в нескольких роутах"""
    query = Product.query

    search_query = request_args.get('q', '').strip()
    manufacturer = request_args.get('manufacturer')
    selected_models = request_args.get('models')
    selected_sizes = request_args.get('sizes')
    min_price = request_args.get('min_price')
    max_price = request_args.get('max_price')
    sort = request_args.get('sort')

    if search_query:
        like = f'%{search_query}%'
        query = query.filter(
            db.or_(Product.manufacturer.ilike(like), Product.model.ilike(like))
        )
    if manufacturer:
        query = query.filter_by(manufacturer=manufacturer)
    if selected_models:
        query = query.filter(Product.model.in_(selected_models.split(',')))
    if selected_sizes:
        query = query.join(Size).filter(Size.size.in_(selected_sizes.split(',')))
    if min_price:
        query = query.filter(Product.price >= int(min_price))
    if max_price:
        query = query.filter(Product.price <= int(max_price))

    sort_map = {
        'price-asc': Product.price.asc(),
        'price-desc': Product.price.desc(),
        'name-asc': Product.model.asc(),
        'name-desc': Product.model.desc(),
        'newest': Product.id.desc(),
        'oldest': Product.id.asc(),
    }
    if sort in sort_map:
        query = query.order_by(sort_map[sort])

    return query


@app.template_global()
def photo_src(filename):
    """Возвращает правильный URL для фото — внешний URL или статический путь."""
    if not filename:
        return url_for('static', filename='assets/logo.png')
    if filename.startswith('http'):
        return filename
    return url_for('static', filename=f'photos/{filename}')


# ─────────────────────────────────────────────
#  Авторизация
# ─────────────────────────────────────────────
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin_dashboard') if current_user.is_admin else url_for('profile'))

    error = None
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username, is_admin=True).first()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('admin_dashboard'))
        error = 'Неверный логин или пароль'

    return render_template('login.html', error=error)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('profile'))

    form = RegisterForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data).first():
            form.email.errors.append('Этот email уже зарегистрирован')
        elif User.query.filter_by(username=form.username.data).first():
            form.username.errors.append('Это имя пользователя уже занято')
        else:
            user = User(username=form.username.data, email=form.email.data)
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash('Добро пожаловать! Аккаунт успешно создан.')
            return redirect(url_for('profile'))

    return render_template('site/register.html', form=form)


@app.route('/user-login', methods=['GET', 'POST'])
def user_login():
    if current_user.is_authenticated:
        return redirect(url_for('profile'))

    form = LoginUserForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data, is_admin=False).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('profile'))
        form.email.errors.append('Неверный email или пароль')

    return render_template('site/user_login.html', form=form)


@app.route('/user-logout')
def user_logout():
    logout_user()
    return redirect(url_for('index'))


@app.route('/profile')
def profile():
    session_id = get_or_create_session_id()
    if current_user.is_authenticated and not current_user.is_admin:
        orders = Order.query.filter(
            (Order.user_id == current_user.id) |
            (Order.customer_email == current_user.email)
        ).order_by(Order.created_at.desc()).all()
    else:
        orders = Order.query.filter_by(session_id=session_id).order_by(Order.created_at.desc()).all()

    response = make_response(render_template('site/profile.html', orders=orders))
    response.set_cookie('session_id', session_id, max_age=60 * 60 * 24 * 30)
    return response


# ─────────────────────────────────────────────
#  Публичный сайт
# ─────────────────────────────────────────────
@app.route('/')
def index():
    categories = {'Одежда': 0, 'Обувь': 1, 'Аксессуары': 2}
    products_by_category = {
        name: Product.query.filter_by(product_cat=cat_id).order_by(Product.id.desc()).limit(9).all()
        for name, cat_id in categories.items()
    }
    return render_template('site/index.html', products_by_category=products_by_category)


@app.route('/catalog/', defaults={'category_id': None})
@app.route('/catalog/<int:category_id>/')
def catalog(category_id):
    search_query = request.args.get('q', '').strip()

    base_q = Product.query
    if category_id is not None:
        base_q = base_q.filter_by(product_cat=category_id)
    if search_query:
        like = f'%{search_query}%'
        base_q = base_q.filter(
            db.or_(Product.manufacturer.ilike(like), Product.model.ilike(like))
        )
    products = base_q.all()

    sizes_q = Size.query.join(Product)
    brands_q = Product.query
    if category_id is not None:
        sizes_q = sizes_q.filter(Product.product_cat == category_id)
        brands_q = brands_q.filter_by(product_cat=category_id)

    sizes_all = [s[0] for s in sizes_q.with_entities(Size.size).distinct().all()]
    brands_all = [b[0] for b in brands_q.with_entities(Product.manufacturer).distinct().all()]

    min_price = db.session.query(db.func.min(Product.price)).scalar() or 0
    max_price = db.session.query(db.func.max(Product.price)).scalar() or 0

    return render_template('site/catalog.html',
                           products=products,
                           category_id=category_id,
                           sizes=sizes_all,
                           brands=brands_all,
                           min_price=min_price,
                           max_price=max_price,
                           search_query=search_query)


@app.route('/load-more')
def load_more():
    start = int(request.args.get('start', 0))
    limit = int(request.args.get('limit', 8))
    query = build_product_query(request.args)
    products = query.offset(start).limit(limit).all()
    total_products = query.count()
    rendered = render_template('products.html', products=products)
    return jsonify({'html': rendered, 'total': total_products})


@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)

    session_id = get_or_create_session_id()
    log_event(session_id, product_id, 'view')

    reviews = Review.query.filter_by(product_id=product_id).order_by(Review.created_at.desc()).all()
    avg_rating = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else None

    uid = current_user.id if current_user.is_authenticated and not current_user.is_admin else None
    recommendations, rec_reasons, rec_signals = get_recommendations(
        session_id, user_id=uid, exclude_ids=[product_id], limit=4
    )

    rec_ratings = {}
    for rp in recommendations:
        revs = rp.reviews
        if revs:
            rec_ratings[rp.id] = round(sum(r.rating for r in revs) / len(revs), 1)

    response = make_response(render_template(
        'site/card-product.html',
        product=product,
        photos=product.photos,
        sizes=product.sizes,
        random_products=recommendations,
        rec_reasons=rec_reasons,
        rec_signals=rec_signals,
        rec_ratings=rec_ratings,
        reviews=reviews,
        avg_rating=avg_rating,
    ))
    response.set_cookie('session_id', session_id, max_age=60 * 60 * 24 * 30)
    return response


@app.route('/product/<int:product_id>/review', methods=['POST'])
def add_review(product_id):
    Product.query.get_or_404(product_id)
    session_id = get_or_create_session_id()

    author_name = request.form.get('author_name', '').strip()
    rating = request.form.get('rating', type=int)
    text = request.form.get('text', '').strip()

    if not author_name or not rating or not text or not (1 <= rating <= 5):
        flash('Заполните все поля')
        return redirect(url_for('product_detail', product_id=product_id))

    db.session.add(Review(
        product_id=product_id,
        session_id=session_id,
        author_name=author_name,
        rating=rating,
        text=text,
    ))
    db.session.commit()
    flash('Спасибо за отзыв!')
    return redirect(url_for('product_detail', product_id=product_id))


# Алиас для обратной совместимости
@app.route('/card-product')
def card_product():
    product_id = request.args.get('product_id')
    return redirect(url_for('product_detail', product_id=product_id))


# ─────────────────────────────────────────────
#  Корзина
# ─────────────────────────────────────────────
@app.route('/cart')
def cart():
    session_id = get_or_create_session_id()
    products = get_cart_grouped(session_id)
    sum_price = sum(item['sum'] for item in products)
    total_count = sum(item['quantity'] for item in products)

    product_ids = [item['product'].id for item in products]
    uid = current_user.id if current_user.is_authenticated and not current_user.is_admin else None
    recommendations, rec_reasons, rec_signals = get_recommendations(
        session_id, user_id=uid, exclude_ids=product_ids, limit=5
    )

    rec_ratings = {}
    for rp in recommendations:
        revs = rp.reviews
        if revs:
            rec_ratings[rp.id] = round(sum(r.rating for r in revs) / len(revs), 1)

    response = make_response(render_template(
        'site/cart.html',
        products=products,
        sum_price=sum_price,
        total_count=total_count,
        delivery_price=400,
        recommendations=recommendations,
        rec_reasons=rec_reasons,
        rec_signals=rec_signals,
        rec_ratings=rec_ratings,
    ))
    response.set_cookie('session_id', session_id, max_age=60 * 60 * 24 * 30)
    return response


@app.route('/add-to-cart/<int:product_id>', methods=['POST', 'GET'])
def add_to_cart(product_id):
    session_id = get_or_create_session_id()

    size = None
    if request.is_json:
        size = request.json.get('size')
    size = size or request.form.get('size') or request.args.get('size')

    product = Product.query.get_or_404(product_id)
    if not size and product.sizes:
        size = product.sizes[0].size
    size = str(size or 'One Size')

    db.session.add(Cart(session_id=session_id, product_id=product_id, size=size))
    db.session.commit()

    # Логируем для рекомендательного агента
    log_event(session_id, product_id, 'cart')

    if request.is_json:
        response = jsonify({'message': 'Товар успешно добавлен в корзину!'})
    else:
        response = redirect(url_for('cart'))
    response.set_cookie('session_id', session_id, max_age=60 * 60 * 24 * 30)
    return response


@app.route('/remove-from-cart/<int:product_id>', methods=['POST', 'GET'])
def remove_from_cart(product_id):
    session_id = get_or_create_session_id()
    size = request.form.get('size') or request.args.get('size')
    query = Cart.query.filter_by(session_id=session_id, product_id=product_id)
    if size:
        query = query.filter_by(size=size)
    for item in query.all():
        db.session.delete(item)
    db.session.commit()
    return redirect(url_for('cart'))


@app.route('/cart/increase/<int:product_id>', methods=['POST', 'GET'])
def cart_increase(product_id):
    session_id = get_or_create_session_id()
    size = str(request.form.get('size') or request.args.get('size') or 'One Size')
    db.session.add(Cart(session_id=session_id, product_id=product_id, size=size))
    db.session.commit()
    return redirect(url_for('cart'))


@app.route('/cart/decrease/<int:product_id>', methods=['POST', 'GET'])
def cart_decrease(product_id):
    session_id = get_or_create_session_id()
    size = request.form.get('size') or request.args.get('size')
    query = Cart.query.filter_by(session_id=session_id, product_id=product_id)
    if size:
        query = query.filter_by(size=size)
    item = query.first()
    if item:
        db.session.delete(item)
        db.session.commit()
    return redirect(url_for('cart'))


@app.route('/cart/clear', methods=['POST', 'GET'])
def cart_clear():
    session_id = get_or_create_session_id()
    Cart.query.filter_by(session_id=session_id).delete()
    db.session.commit()
    return redirect(url_for('cart'))


# ─────────────────────────────────────────────
#  Логирование клика по рекомендации
# ─────────────────────────────────────────────
@app.route('/rec-click/<int:product_id>', methods=['POST'])
def rec_click(product_id):
    session_id = get_or_create_session_id()
    log_event(session_id, product_id, 'rec_click')
    response = jsonify({'ok': True})
    response.set_cookie('session_id', session_id, max_age=60 * 60 * 24 * 30)
    return response


# ─────────────────────────────────────────────
#  Оформление заказа
# ─────────────────────────────────────────────
@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    session_id = get_or_create_session_id()
    cart_products = get_cart_grouped(session_id)

    if not cart_products:
        flash('Корзина пуста')
        return redirect(url_for('cart'))

    form = OrderForm()
    if form.validate_on_submit():
        total_price = sum(item['sum'] for item in cart_products)

        order = Order(
            session_id=session_id,
            user_id=current_user.id if current_user.is_authenticated else None,
            customer_name=form.customer_name.data,
            customer_phone=form.customer_phone.data,
            customer_email=form.customer_email.data,
            delivery_address=form.delivery_address.data,
            total_price=total_price,
            delivery_price=400,
            status='new'
        )
        db.session.add(order)
        db.session.flush()  # Получаем order.id до commit

        for item in cart_products:
            order_item = OrderItem(
                order_id=order.id,
                product_id=item['product'].id,
                size=item['size'],
                quantity=item['quantity'],
                price=item['product'].price
            )
            db.session.add(order_item)
            # Логируем покупку для рекомендательного агента
            log_event(session_id, item['product'].id, 'purchase')

        # Очищаем корзину после заказа
        Cart.query.filter_by(session_id=session_id).delete()
        db.session.commit()

        flash(f'Заказ №{order.id} успешно оформлен!')
        return redirect(url_for('order_success', order_id=order.id))

    total_price = sum(item['sum'] for item in cart_products)
    response = make_response(render_template(
        'site/checkout_cart.html',
        products=cart_products,
        total_price=total_price,
        delivery_price=400,
        form=form
    ))
    response.set_cookie('session_id', session_id, max_age=60 * 60 * 24 * 30)
    return response


@app.route('/order/<int:order_id>/success')
def order_success(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('site/order_success.html', order=order)


@app.route('/order/<int:order_id>/pay')
def order_pay(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('site/order_pay.html', order=order)


@app.route('/order/<int:order_id>/upload-receipt', methods=['GET', 'POST'])
def order_upload_receipt(order_id):
    order = Order.query.get_or_404(order_id)

    if request.method == 'POST':
        file = request.files.get('receipt')
        if not file or not file.filename:
            flash('Выберите файл')
            return redirect(request.url)

        filename = f"receipt_{order_id}_{secure_filename(file.filename)}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        existing = Receipt.query.filter_by(order_id=order_id).first()
        if existing:
            existing.filename = filename
        else:
            db.session.add(Receipt(order_id=order_id, filename=filename))

        if order.status == 'new':
            order.status = 'awaiting_confirmation'
        db.session.commit()

        flash('Чек успешно загружен! Мы проверим оплату и свяжемся с вами.')
        return redirect(url_for('order_success', order_id=order_id))

    return render_template('site/upload_receipt.html', order=order)


# ─────────────────────────────────────────────
#  Статические страницы
# ─────────────────────────────────────────────
@app.route('/exchange')
def exchange():
    return render_template('site/exchange.html')

@app.route('/delivery')
def delivery():
    return render_template('site/delivery.html')

@app.route('/conditions')
def conditions():
    return render_template('site/conditions.html')

@app.route('/faq')
def faq():
    return render_template('site/faq.html')

@app.route('/polit')
def polit():
    return render_template('site/polit.html')

@app.route('/map')
def map_page():
    return render_template('site/map.html')

@app.route('/payment')
def payment():
    product_id = request.args.get('product_id', type=int)
    size = request.args.get('size', type=str)
    product = Product.query.get_or_404(product_id)
    return render_template('site/payment.html', product=product, size=size)

@app.route('/upload-receipt')
def upload_receipt():
    return render_template('site/upload-receipt.html')

@app.route('/payment-id')
def payment_id():
    return render_template('site/payment-id.html')


# ─────────────────────────────────────────────
#  Админ-панель
# ─────────────────────────────────────────────
@app.route('/admin')
@admin_required
def admin_dashboard():
    page = request.args.get('page', 1, type=int)
    products = Product.query.order_by(Product.id.desc()).paginate(page=page, per_page=25)
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(10).all()
    total_orders = Order.query.count()
    new_orders = Order.query.filter_by(status='new').count()
    return render_template('admin_dashboard.html',
                           products=products,
                           recent_orders=recent_orders,
                           total_orders=total_orders,
                           new_orders=new_orders)


@app.route('/admin/orders')
@admin_required
def admin_orders():
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status')
    query = Order.query.order_by(Order.created_at.desc())
    if status_filter:
        query = query.filter_by(status=status_filter)
    orders = query.paginate(page=page, per_page=25)
    return render_template('admin_orders.html', orders=orders, status_filter=status_filter)


@app.route('/admin/orders/<int:order_id>/status', methods=['POST'])
@admin_required
def update_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get('status')
    valid_statuses = ['new', 'awaiting_confirmation', 'paid', 'shipped', 'delivered', 'cancelled']
    if new_status in valid_statuses:
        order.status = new_status
        db.session.commit()
        flash(f'Статус заказа #{order.id} обновлён')
    return redirect(url_for('admin_orders'))


@app.route('/admin/analytics')
@admin_required
def admin_analytics():
    paid_statuses = ['paid', 'shipped', 'delivered']
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    # Выручка по дням за последние 30 дней
    paid_orders = Order.query.filter(
        Order.status.in_(paid_statuses),
        Order.created_at >= thirty_days_ago
    ).all()
    revenue_map = {}
    for order in paid_orders:
        day = order.created_at.strftime('%d.%m')
        revenue_map[day] = revenue_map.get(day, 0) + order.total_price + order.delivery_price

    revenue_labels, revenue_data = [], []
    for i in range(29, -1, -1):
        day = (datetime.utcnow() - timedelta(days=i)).strftime('%d.%m')
        revenue_labels.append(day)
        revenue_data.append(int(revenue_map.get(day, 0)))

    # Распределение заказов по статусам
    status_labels_map = {
        'new': 'Новый', 'awaiting_confirmation': 'Чек на проверке',
        'paid': 'Оплачен', 'shipped': 'Отправлен',
        'delivered': 'Доставлен', 'cancelled': 'Отменён',
    }
    raw_counts = db.session.query(Order.status, db.func.count(Order.id)).group_by(Order.status).all()
    status_labels = [status_labels_map.get(s, s) for s, _ in raw_counts]
    status_data = [c for _, c in raw_counts]

    # Воронка конверсии (уникальные сессии на каждом шаге)
    def _count_sessions(event_type):
        return (db.session.query(UserEvent.session_id)
                .filter_by(event_type=event_type).distinct().count())

    view_sessions = _count_sessions('view')
    cart_sessions = _count_sessions('cart')
    purchase_sessions = _count_sessions('purchase')
    rec_click_sessions = _count_sessions('rec_click')

    # Сессии кликнувшие по рекомендации и затем купившие
    rec_click_subq = (db.session.query(UserEvent.session_id)
                      .filter_by(event_type='rec_click').distinct().subquery())
    rec_converted = (db.session.query(UserEvent.session_id)
                     .filter_by(event_type='purchase')
                     .filter(UserEvent.session_id.in_(rec_click_subq))
                     .distinct().count())
    rec_ctr = round(rec_click_sessions / view_sessions * 100, 1) if view_sessions else 0
    rec_conversion = round(rec_converted / rec_click_sessions * 100, 1) if rec_click_sessions else 0

    # Топ-10 товаров по покупкам
    top_q = (db.session.query(UserEvent.product_id, db.func.count(UserEvent.id).label('cnt'))
             .filter_by(event_type='purchase')
             .group_by(UserEvent.product_id)
             .order_by(db.func.count(UserEvent.id).desc())
             .limit(10).all())
    top_labels, top_data = [], []
    for product_id, cnt in top_q:
        p = db.session.get(Product, product_id)
        if p:
            top_labels.append(f"{p.manufacturer} {p.model}")
            top_data.append(cnt)

    # KPI-показатели
    total_revenue = int(sum(o.total_price + o.delivery_price
                            for o in Order.query.filter(Order.status.in_(paid_statuses)).all()))
    total_orders = Order.query.count()
    new_orders = Order.query.filter_by(status='new').count()
    awaiting = Order.query.filter_by(status='awaiting_confirmation').count()
    conversion_rate = round(purchase_sessions / view_sessions * 100, 1) if view_sessions else 0

    return render_template('admin_analytics.html',
        revenue_labels=json.dumps(revenue_labels),
        revenue_data=json.dumps(revenue_data),
        status_labels=json.dumps(status_labels),
        status_data=json.dumps(status_data),
        funnel_data=json.dumps([view_sessions, cart_sessions, purchase_sessions]),
        top_labels=json.dumps(top_labels),
        top_data=json.dumps(top_data),
        total_revenue=total_revenue,
        total_orders=total_orders,
        new_orders=new_orders,
        awaiting=awaiting,
        conversion_rate=conversion_rate,
        rec_click_sessions=rec_click_sessions,
        rec_converted=rec_converted,
        rec_ctr=rec_ctr,
        rec_conversion=rec_conversion,
    )


@app.route('/admin/orders/<int:order_id>/confirm-payment', methods=['POST'])
@admin_required
def confirm_payment(order_id):
    order = Order.query.get_or_404(order_id)
    order.status = 'paid'
    db.session.commit()
    flash(f'Оплата заказа #{order.id} подтверждена')
    return redirect(url_for('admin_orders'))


@app.route('/add', methods=['GET', 'POST'])
@admin_required
def add_product():
    form = ProductForm()
    if form.validate_on_submit():
        product = Product(
            manufacturer=form.manufacturer.data,
            model=form.model.data,
            article_number=form.article_number.data,
            description=form.description.data,
            price=form.price.data,
            crossed_out_price=form.crossed_out_price.data,
            product_cat=form.product_cat.data
        )
        db.session.add(product)
        db.session.commit()

        for photo_form in form.photos.entries:
            photo = photo_form.photo.data
            if photo:
                filename = secure_filename(photo.filename)
                photo.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                db.session.add(Photo(filename=filename, product_id=product.id))

        for size_form in form.sizes.entries:
            size_data = size_form.size.data
            if size_data:
                if '-' in size_data:
                    start, end = size_data.split('-')
                    for s in range(int(start), int(end) + 1):
                        db.session.add(Size(size=s, product_id=product.id))
                else:
                    db.session.add(Size(size=int(size_data), product_id=product.id))

        db.session.commit()
        flash('Товар успешно добавлен')
        return redirect(url_for('add_product'))
    elif form.errors:
        flash(str(form.errors))

    return render_template('add_product.html', form=form)


@app.route('/edit/<int:product_id>', methods=['GET', 'POST'])
@admin_required
def edit_product(product_id):
    product = Product.query.get_or_404(product_id)

    if request.method == 'POST':
        product.manufacturer = request.form['manufacturer']
        product.model = request.form['model']
        product.article_number = request.form['article_number']
        product.description = request.form.get('description', '')
        product.price = float(request.form['price'])
        product.crossed_out_price = float(request.form['crossed_out_price'])
        product.product_cat = int(request.form['product_cat'])

        existing_photos = request.form.getlist('existing_photos')
        for photo in product.photos:
            if photo.filename not in existing_photos:
                db.session.delete(photo)

        for photo in request.files.getlist('photos'):
            if photo.filename:
                filename = secure_filename(photo.filename)
                photo.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                db.session.add(Photo(filename=filename, product_id=product.id))

        Size.query.filter_by(product_id=product.id).delete()
        for size in request.form.getlist('sizes'):
            if '-' in size:
                start, end = size.split('-')
                for s in range(int(start), int(end) + 1):
                    db.session.add(Size(size=s, product_id=product.id))
            else:
                db.session.add(Size(size=int(size), product_id=product.id))

        db.session.commit()
        flash('Товар успешно обновлён')
        return redirect(url_for('edit_product', product_id=product.id))

    return render_template('edit_product.html', product=product)


@app.route('/delete/<int:product_id>', methods=['POST'])
@admin_required
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    flash('Товар успешно удалён')
    return redirect(url_for('admin_dashboard'))


# ─────────────────────────────────────────────
#  CLI команды
# ─────────────────────────────────────────────
@app.cli.command('create-admin')
def create_admin():
    """Создать администратора: flask create-admin"""
    username = input('Логин: ')
    password = input('Пароль: ')
    email = input('Email: ')
    existing = User.query.filter_by(username=username).first()
    if existing:
        print(f'Пользователь {username} уже существует')
        return
    admin = User(username=username, email=email, is_admin=True)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    print(f'Администратор {username} создан!')


# ─────────────────────────────────────────────
#  Обработчики ошибок
# ─────────────────────────────────────────────
@app.errorhandler(404)
def not_found(error):
    app.logger.warning(f'404 {error}: {request.url}')
    return render_template('errors/404.html'), 404


@app.errorhandler(403)
def forbidden(error):
    app.logger.warning(f'403 {error}: {request.url}')
    return render_template('errors/403.html'), 403


@app.errorhandler(500)
def server_error(error):
    db.session.rollback()
    app.logger.error(f'500: {error} — {request.url}')
    return render_template('errors/500.html'), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8090))
    app.run(host='0.0.0.0', port=port, debug=os.environ.get('DEBUG', 'True') == 'True')

