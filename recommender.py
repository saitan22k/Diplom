import json
import os
from collections import defaultdict

from models import Product, Review, UserEvent

# Веса для каждого типа события — основа весовой модели
EVENT_WEIGHTS = {'view': 1, 'cart': 3, 'purchase': 5}

# Вес отзыва зависит от оценки: высокая оценка = сильный сигнал интереса
def _review_weight(rating):
    return {5: 4.0, 4: 2.0, 3: 0.5, 2: -1.0, 1: -2.0}.get(rating, 0)


def build_user_profile(session_id, user_id=None):
    """
    Строит профиль интересов на основе истории событий И отзывов.
    Для авторизованных пользователей объединяет данные всех их сессий.
    Отзывы — явная обратная связь: 5★ весит как покупка, 1★ снижает интерес к бренду.
    """
    if user_id:
        events = UserEvent.query.filter(
            (UserEvent.user_id == user_id) | (UserEvent.session_id == session_id)
        ).all()
        reviews = Review.query.filter(
            (Review.session_id == session_id)
        ).all()
    else:
        events = UserEvent.query.filter_by(session_id=session_id).all()
        reviews = Review.query.filter_by(session_id=session_id).all()

    category_scores = defaultdict(float)
    manufacturer_scores = defaultdict(float)
    interacted_ids = set()

    for event in events:
        weight = EVENT_WEIGHTS.get(event.event_type, 1)
        product = event.product
        if product:
            category_scores[product.product_cat] += weight
            manufacturer_scores[product.manufacturer] += weight
            interacted_ids.add(event.product_id)

    # Явная обратная связь через отзывы — усиливает или снижает интерес
    for review in reviews:
        product = review.product
        if product:
            w = _review_weight(review.rating)
            category_scores[product.product_cat] += w
            manufacturer_scores[product.manufacturer] += w

    return {
        'category_scores': dict(category_scores),
        'manufacturer_scores': dict(manufacturer_scores),
        'interacted_ids': interacted_ids,
        'event_count': len(events) + len(reviews),
        'review_count': len(reviews),
    }


def get_candidates(profile, limit=20):
    """
    Content-based отбор кандидатов по профилю пользователя.
    Приоритет: топ-бренд + топ-категория → топ-категории → новинки.
    """
    exclude_ids = profile['interacted_ids']
    top_cats = sorted(profile['category_scores'].items(), key=lambda x: x[1], reverse=True)
    top_mfrs = sorted(profile['manufacturer_scores'].items(), key=lambda x: x[1], reverse=True)

    seen_ids = set(exclude_ids)
    candidates = []

    def _query(filters):
        q = Product.query
        for f in filters:
            q = q.filter(f)
        if seen_ids:
            q = q.filter(~Product.id.in_(seen_ids))
        return q.limit(limit - len(candidates)).all()

    # Топ-категория + топ-бренд
    if top_cats and top_mfrs:
        results = _query([
            Product.product_cat == top_cats[0][0],
            Product.manufacturer == top_mfrs[0][0],
        ])
        for p in results:
            seen_ids.add(p.id)
            candidates.append(p)

    # Топ-2 категории
    for cat_id, _ in top_cats[:2]:
        if len(candidates) >= limit:
            break
        results = _query([Product.product_cat == cat_id])
        for p in results:
            seen_ids.add(p.id)
            candidates.append(p)

    # Резервный пул — новинки
    if len(candidates) < 8:
        fallback = Product.query
        if seen_ids:
            fallback = fallback.filter(~Product.id.in_(seen_ids))
        for p in fallback.order_by(Product.id.desc()).limit(limit - len(candidates)).all():
            candidates.append(p)

    return candidates[:limit]


def _get_review_summary(product_id):
    """Возвращает средний рейтинг и последние 2 отзыва для LLM-контекста."""
    reviews = (
        Review.query
        .filter_by(product_id=product_id)
        .order_by(Review.created_at.desc())
        .limit(3)
        .all()
    )
    if not reviews:
        return None
    avg = sum(r.rating for r in reviews) / len(reviews)
    snippets = [f'"{r.text[:80]}…"' if len(r.text) > 80 else f'"{r.text}"' for r in reviews[:2]]
    return {'avg_rating': round(avg, 1), 'count': len(reviews), 'snippets': snippets}


def _rank_with_llm(candidates, history_products):
    """
    LLM-слой: Claude получает профиль и кандидатов,
    возвращает ранжированный список с объяснениями.
    """
    api_key = os.environ.get('ANTHROPIC_API_KEY', '')
    if not api_key or api_key == 'пока_оставь_пустым':
        return None, None

    try:
        from anthropic import Anthropic
        client = Anthropic(api_key=api_key)

        history_text = ''
        if history_products:
            action_map = {
                'view': 'просмотрел',
                'cart': 'добавил в корзину',
                'purchase': 'купил',
                'review_5star': 'оставил отзыв ★★★★★ (очень понравился)',
                'review_4star': 'оставил отзыв ★★★★ (понравился)',
                'review_3star': 'оставил отзыв ★★★ (нейтрально)',
                'review_2star': 'оставил отзыв ★★ (не понравился)',
                'review_1star': 'оставил отзыв ★ (разочарован)',
            }
            lines = [
                f"- {p['manufacturer']} {p['model']} ({p['category']}, {p['price']}₽)"
                f" — {action_map.get(p['event'], p['event'])}"
                for p in history_products[:15]
            ]
            history_text = 'История пользователя (просмотры, корзина, покупки и его отзывы):\n' + '\n'.join(lines)

        candidate_lines = []
        for i, p in enumerate(candidates):
            line = f"{i + 1}. ID:{p.id} {p.manufacturer} {p.model} ({p.category_name}, {int(p.price)}₽)"
            rev = _get_review_summary(p.id)
            if rev:
                line += f" | Рейтинг: {rev['avg_rating']}/5 ({rev['count']} отз.)"
                if rev['snippets']:
                    line += f" | Мнения: {'; '.join(rev['snippets'])}"
            candidate_lines.append(line)
        candidates_text = '\n'.join(candidate_lines)

        prompt = f"""Ты — агент рекомендаций интернет-магазина одежды и кроссовок.

{history_text}

Доступные товары для рекомендации (с рейтингами и отзывами покупателей):
{candidates_text}

Выбери 4 наиболее подходящих товара для этого пользователя.
Для каждого товара укажи:
- reason: одна фраза 5-8 слов объясняющая почему товар подходит этому конкретному пользователю (не упоминай названия других товаров)
- signal: один из четырёх вариантов: "hot" (популярный выбор), "top" (высокий рейтинг), "style" (соответствует стилю пользователя), "new" (новинка)

Ответь строго в формате JSON:
{{"recommendations": [
  {{"id": <id товара>, "reason": "<фраза>", "signal": "<hot|top|style|new>"}},
  {{"id": <id товара>, "reason": "<фраза>", "signal": "<hot|top|style|new>"}},
  {{"id": <id товара>, "reason": "<фраза>", "signal": "<hot|top|style|new>"}},
  {{"id": <id товара>, "reason": "<фраза>", "signal": "<hot|top|style|new>"}}
]}}

Только JSON, без дополнительного текста."""

        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=500,
            messages=[{'role': 'user', 'content': prompt}],
        )

        raw = response.content[0].text.strip()
        # Убираем markdown-обёртку если модель добавила ```json ... ```
        if raw.startswith('```'):
            raw = raw.split('```')[1]
            if raw.startswith('json'):
                raw = raw[4:]
            raw = raw.strip()

        data = json.loads(raw)
        rec_ids = [r['id'] for r in data['recommendations']]
        reasons = {r['id']: r['reason'] for r in data['recommendations']}
        signals = {r['id']: r.get('signal', 'style') for r in data['recommendations']}
        ranked = [p for pid in rec_ids for p in candidates if p.id == pid]
        return ranked, reasons, signals

    except Exception as e:
        print(f"[RECOMMENDER ERROR] {type(e).__name__}: {e}")
        return None, None, None


def get_recommendations(session_id, user_id=None, exclude_ids=None, limit=4):
    """
    Главная функция агента.
    1. Строит профиль пользователя (весовая модель по событиям + отзывам)
       Для авторизованных — объединяет историю всех сессий по user_id.
    2. Отбирает кандидатов (content-based)
    3. Ранжирует через LLM (с fallback на content-based)
    Возвращает (список товаров, причины {id: str}, сигналы {id: str}).
    """
    profile = build_user_profile(session_id, user_id=user_id)

    if exclude_ids:
        profile['interacted_ids'].update(exclude_ids)

    # Нет истории — показываем новинки
    if profile['event_count'] == 0:
        products = Product.query.order_by(Product.id.desc()).limit(limit).all()
        return products, {}, {}

    candidates = get_candidates(profile, limit=20)
    if not candidates:
        return [], {}, {}

    # Собираем историю для LLM-контекста (все сессии пользователя если авторизован)
    if user_id:
        events_q = UserEvent.query.filter(
            (UserEvent.user_id == user_id) | (UserEvent.session_id == session_id)
        )
    else:
        events_q = UserEvent.query.filter_by(session_id=session_id)

    events = events_q.order_by(UserEvent.created_at.desc()).limit(15).all()
    history = [
        {**e.product.to_dict(), 'event': e.event_type}
        for e in events if e.product
    ]

    # Добавляем отзывы пользователя — явная обратная связь для LLM
    user_reviews = (
        Review.query
        .filter_by(session_id=session_id)
        .order_by(Review.created_at.desc())
        .limit(5)
        .all()
    )
    for rev in user_reviews:
        if rev.product:
            history.append({
                **rev.product.to_dict(),
                'event': f'review_{rev.rating}star',
            })

    ranked, reasons, signals = _rank_with_llm(candidates, history)

    if ranked:
        return ranked[:limit], reasons or {}, signals or {}

    # Fallback: content-based без LLM
    return candidates[:limit], {}, {}
