# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Setup
python -m venv .venv
source .venv/bin/activate        # Linux/macOS
.venv\Scripts\activate           # Windows

pip install -r requirements.txt

# Database
flask db upgrade                 # apply migrations
flask db migrate -m "..."        # create migration after model changes
flask create-admin               # interactive prompt to create an admin user

# Seed data
python seed_100.py               # seed ~100 products for development

# Run
python app.py                    # starts on http://localhost:8090
```

There are no automated tests in this project.

## Environment variables

Copy `.env` and fill in the required values:

| Variable | Description |
|---|---|
| `SECRET_KEY` | Flask secret key (`python -c "import secrets; print(secrets.token_hex(24))"`) |
| `DATABASE_URL` | SQLAlchemy URI, defaults to `sqlite:///db.sqlite3` |
| `ANTHROPIC_API_KEY` | Required for the LLM recommendation layer in `recommender.py` |
| `DEBUG` | `True` / `False` |

## Architecture

Single-file Flask app ([app.py](app.py)) backed by SQLite via Flask-Migrate/Alembic.

**Layer split:**
- [app.py](app.py) — all routes and business logic
- [models.py](models.py) — SQLAlchemy models + `db` and `bcrypt` instances
- [forms.py](forms.py) — WTForms: `ProductForm` (admin product creation) and `OrderForm` (checkout)
- [recommender.py](recommender.py) — recommendation agent (see below)
- [templates/site/](templates/site/) — public storefront (Jinja2)
- [templates/](templates/) (`admin*.html`, `add_product.html`, `edit_product.html`, `login.html`) — admin panel

**Cart:** Anonymous and cookie-based. Each visitor gets a UUID in the `session_id` cookie. `Cart` rows are keyed by `session_id`; `get_cart_grouped()` collapses multiple rows for the same `(product_id, size)` pair into a quantity count.

**Product categories:** Stored as integers on `Product.product_cat` — `0` = Одежда, `1` = Обувь, `2` = Аксессуары. This constant is used across routes, templates, and the recommender.

**Photo URLs:** The `photo_src()` template global (registered via `@app.template_global()`) handles two cases — filenames stored locally in `static/photos/` and external URLs starting with `http`. Always use `photo_src(filename)` in templates rather than constructing paths manually.

**Order status lifecycle:** `new` → `awaiting_confirmation` (after receipt upload) → `paid` → `shipped` → `delivered` / `cancelled`. Admin can update status at `/admin/orders/<id>/status` or confirm payment at `/admin/orders/<id>/confirm-payment`.

**Admin access:** Requires `is_admin=True` on the `User` record. Admin panel is at `/admin`; login at `/login` (not `/admin/login` — `ADMIN_README.md` is outdated on this point).

**Migrations:** After changing [models.py](models.py), run `flask db migrate -m "description"` then `flask db upgrade`. History is in [migrations/versions/](migrations/versions/).

## Recommendation system (`recommender.py`)

Three-layer pipeline called on every product detail page and cart page:

1. **Profile builder** — `build_user_profile(session_id)` scores categories and brands from `UserEvent` history using weights: `view=1`, `cart=3`, `purchase=5`.
2. **Candidate selection** — `get_candidates(profile)` content-based query: top-brand × top-category → top-2 categories → newest products as fallback.
3. **LLM ranking** — `_rank_with_llm(candidates, history)` sends candidates to `claude-haiku-4-5-20251001` and parses a JSON response with ranked IDs and Russian-language reasons. Falls back to content-based order if `ANTHROPIC_API_KEY` is absent or the API call fails.

Every `view`, `cart`, and `purchase` action is written to `UserEvent` via `log_event()` in [app.py](app.py). `Product.to_dict()` is the serialisation format passed to the LLM.

## Known issue

`app.py:216` has a typo — `build_prodыыuct_query` (Cyrillic characters in identifier). The `/load-more` endpoint is broken; fix by renaming to `build_product_query`.
