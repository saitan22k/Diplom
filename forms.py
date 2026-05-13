from flask_wtf import FlaskForm
from wtforms import (DecimalField, FieldList, FileField, FormField,
                     PasswordField, SelectField, StringField, SubmitField, TextAreaField)
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional


class PhotoForm(FlaskForm):
    class Meta:
        csrf = False  # Вложенные формы не требуют CSRF

    photo = FileField('Фотография')


class SizeForm(FlaskForm):
    class Meta:
        csrf = False

    size = StringField('Размер')


class ProductForm(FlaskForm):
    manufacturer = StringField('Производитель', validators=[DataRequired()])
    model = StringField('Модель', validators=[DataRequired()])
    article_number = StringField('Артикул товара', validators=[DataRequired()])
    description = TextAreaField('Описание товара', validators=[Optional(), Length(max=2000)])
    price = DecimalField('Цена', validators=[DataRequired()])
    crossed_out_price = DecimalField('Зачёркнутая цена', validators=[DataRequired()])
    product_cat = SelectField(
        'Категория товара',
        choices=[('0', 'Одежда'), ('1', 'Обувь'), ('2', 'Аксессуары')],
        coerce=int
    )
    photos = FieldList(FormField(PhotoForm), min_entries=1)
    sizes = FieldList(FormField(SizeForm), min_entries=1)
    submit = SubmitField('Сохранить')


class RegisterForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired(), Length(min=6)])
    password2 = PasswordField('Повторите пароль', validators=[DataRequired(), EqualTo('password', message='Пароли не совпадают')])
    submit = SubmitField('Зарегистрироваться')


class LoginUserForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired()])
    submit = SubmitField('Войти')


class OrderForm(FlaskForm):
    customer_name = StringField('Имя и фамилия', validators=[DataRequired(), Length(min=2, max=200)])
    customer_phone = StringField('Телефон', validators=[DataRequired(), Length(min=7, max=50)])
    customer_email = StringField('Email', validators=[Optional(), Email()])
    delivery_address = TextAreaField('Адрес доставки', validators=[Optional(), Length(max=500)])
    submit = SubmitField('Оформить заказ')
