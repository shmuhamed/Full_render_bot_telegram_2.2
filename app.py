import os
import logging
import threading
import time
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_admin import Admin
from flask_admin.contrib.sqla import ModelView
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ВАШИ ДАННЫЕ
app = Flask(__name__)
app.config['SECRET_KEY'] = 'suvtekin-secret-key-2024-muha-muhamed'
TELEGRAM_TOKEN = '8586126815:AAHAGyah7Oz-8mHzUcFvRcHV3Dsug3sPT4g'
TELEGRAM_ADMIN_ID = '6349730260'

# База данных
database_url = os.getenv('DATABASE_URL')
if database_url and database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cars.db'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Импортируем и инициализируем базу данных
from flask_sqlalchemy import SQLAlchemy
db = SQLAlchemy(app)

# Модели базы данных
class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    telegram_id = db.Column(db.String(50))
    role = db.Column(db.String(20), default='user')
    permissions = db.Column(db.Text, default='{}')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def get_permissions(self):
        return json.loads(self.permissions) if self.permissions else {}
    
    def set_permissions(self, perms):
        self.permissions = json.dumps(perms)
    
    def is_authenticated(self):
        return True
    
    def is_active(self):
        return True
    
    def is_anonymous(self):
        return False
    
    def get_id(self):
        return str(self.id)

class Car(db.Model):
    __tablename__ = 'cars'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    price_usd = db.Column(db.Float, nullable=False)
    price_category = db.Column(db.String(50))
    brand = db.Column(db.String(100))
    model = db.Column(db.String(100))
    year = db.Column(db.Integer)
    mileage_km = db.Column(db.Integer)
    fuel_type = db.Column(db.String(50))
    transmission = db.Column(db.String(50))
    color = db.Column(db.String(50))
    engine_capacity = db.Column(db.Float)
    photo_url = db.Column(db.String(500))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def get_formatted_price(self):
        return f"${self.price_usd:,.0f}"
    
    def get_formatted_mileage(self):
        return f"{self.mileage_km:,} км"

class Order(db.Model):
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    car_id = db.Column(db.Integer, db.ForeignKey('cars.id'))
    telegram_user_id = db.Column(db.String(50))
    telegram_username = db.Column(db.String(100))
    telegram_first_name = db.Column(db.String(100))
    telegram_last_name = db.Column(db.String(100))
    full_name = db.Column(db.String(200))
    phone = db.Column(db.String(50))
    email = db.Column(db.String(100))
    message = db.Column(db.Text)
    status = db.Column(db.String(20), default='new')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    car = db.relationship('Car', backref='orders')

class PriceCategory(db.Model):
    __tablename__ = 'price_categories'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    min_price_usd = db.Column(db.Float)
    max_price_usd = db.Column(db.Float)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Инициализация базы данных
def init_database():
    with app.app_context():
        db.create_all()
        
        # Создаем админа
        if not User.query.filter_by(username='muha').first():
            admin_user = User(
                username='muha',
                password=generate_password_hash('muhamed'),
                role='admin'
            )
            db.session.add(admin_user)
            logger.info("✅ Создан пользователь admin: muha")
        
        # Создаем ценовые категории
        categories = [
            ('0-3000$', 0, 3000),
            ('3000-6000$', 3000, 6000),
            ('6000-10000$', 6000, 10000),
            ('10000-20000$', 10000, 20000),
            ('20000+$', 20000, 1000000)
        ]
        
        for name, min_p, max_p in categories:
            if not PriceCategory.query.filter_by(name=name).first():
                category = PriceCategory(
                    name=name,
                    min_price_usd=min_p,
                    max_price_usd=max_p,
                    is_active=True
                )
                db.session.add(category)
        
        # Добавляем примеры автомобилей
        if Car.query.count() == 0:
            sample_cars = [
                {
                    'title': 'Toyota Camry 2020',
                    'description': 'Отличное состояние, полная комплектация. Кондиционер, кожаный салон, навигация.',
                    'price_usd': 25000,
                    'price_category': '20000+$',
                    'brand': 'Toyota',
                    'model': 'Camry',
                    'year': 2020,
                    'mileage_km': 45000,
                    'fuel_type': 'Бензин',
                    'transmission': 'Автомат',
                    'color': 'Черный',
                    'engine_capacity': 2.5,
                    'photo_url': 'https://images.unsplash.com/photo-1621007947382-bb3c3994e3fb'
                },
                {
                    'title': 'Honda Civic 2018',
                    'description': 'Экономичный и надежный автомобиль. Отличное состояние, сервисная история.',
                    'price_usd': 18000,
                    'price_category': '10000-20000$',
                    'brand': 'Honda',
                    'model': 'Civic',
                    'year': 2018,
                    'mileage_km': 60000,
                    'fuel_type': 'Бензин',
                    'transmission': 'Механика',
                    'color': 'Белый',
                    'engine_capacity': 1.8,
                    'photo_url': 'https://images.unsplash.com/photo-1593941707882-a5bba5338fe2'
                },
                {
                    'title': 'BMW X5 2019',
                    'description': 'Премиум внедорожник. Полный привод, кожаный салон, все опции.',
                    'price_usd': 45000,
                    'price_category': '20000+$',
                    'brand': 'BMW',
                    'model': 'X5',
                    'year': 2019,
                    'mileage_km': 35000,
                    'fuel_type': 'Дизель',
                    'transmission': 'Автомат',
                    'color': 'Серый',
                    'engine_capacity': 3.0,
                    'photo_url': 'https://images.unsplash.com/photo-1555212697-194d092e3b8f'
                }
            ]
            
            for car_data in sample_cars:
                car = Car(**car_data)
                db.session.add(car)
        
        db.session.commit()
        logger.info("✅ База данных инициализирована")

# Настройка Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Кастомная ModelView для админки
class AdminModelView(ModelView):
    def is_accessible(self):
        return current_user.is_authenticated and current_user.role == 'admin'
    
    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('login'))

class CarModelView(AdminModelView):
    column_list = ['id', 'title', 'price_usd', 'mileage_km', 'brand', 'model', 'year', 'is_active']
    column_searchable_list = ['title', 'brand', 'model']
    column_filters = ['price_category', 'year', 'is_active']
    column_labels = {
        'price_usd': 'Цена ($)',
        'mileage_km': 'Пробег (км)'
    }
    form_columns = ['title', 'description', 'price_usd', 'mileage_km', 'brand', 'model', 
                   'year', 'fuel_type', 'transmission', 'color', 
                   'engine_capacity', 'photo_url', 'is_active']

class OrderModelView(AdminModelView):
    column_list = ['id', 'car', 'full_name', 'phone', 'status', 'created_at']
    column_filters = ['status']
    column_searchable_list = ['full_name', 'phone']
    form_columns = ['status', 'car']
    column_formatters = {
        'car': lambda v, c, m, p: m.car.title if m.car else 'N/A'
    }

class UserModelView(AdminModelView):
    column_list = ['id', 'username', 'role', 'telegram_id', 'created_at']
    form_columns = ['username', 'password', 'role', 'telegram_id']
    
    def on_model_change(self, form, model, is_created):
        if form.password.data:
            model.password = generate_password_hash(form.password.data)

class PriceCategoryModelView(AdminModelView):
    column_list = ['id', 'name', 'min_price_usd', 'max_price_usd', 'is_active']
    column_labels = {
        'min_price_usd': 'Мин цена ($)',
        'max_price_usd': 'Макс цена ($)'
    }
    form_columns = ['name', 'min_price_usd', 'max_price_usd', 'is_active']

# Создаем админ-панель
admin = Admin(app, name='Suvtekin Auto', template_mode='bootstrap3')
admin.add_view(CarModelView(Car, db.session, name='Автомобили', category='Управление'))
admin.add_view(OrderModelView(Order, db.session, name='Заказы', category='Управление'))
admin.add_view(PriceCategoryModelView(PriceCategory, db.session, name='Категории цен', category='Настройки'))
admin.add_view(UserModelView(User, db.session, name='Пользователи', category='Администрирование'))

# Роуты для веб-приложения
@app.route('/')
def index():
    return redirect(url_for('admin.index'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin.index'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password, password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('admin.index'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')
    
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Вход - Suvtekin Auto</title>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body { font-family: Arial, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 20px; }
            .login-box { background: white; border-radius: 10px; box-shadow: 0 10px 40px rgba(0,0,0,0.2); width: 100%; max-width: 400px; overflow: hidden; }
            .login-header { background: #2c3e50; color: white; padding: 30px; text-align: center; }
            .login-header h1 { margin: 0; font-size: 24px; }
            .login-form { padding: 30px; }
            .form-group { margin-bottom: 20px; }
            .form-group label { display: block; margin-bottom: 5px; color: #333; }
            .form-group input { width: 100%; padding: 12px; border: 1px solid #ddd; border-radius: 5px; font-size: 16px; }
            .login-btn { background: #3498db; color: white; border: none; padding: 12px; width: 100%; border-radius: 5px; font-size: 16px; cursor: pointer; }
            .login-btn:hover { background: #2980b9; }
            .login-footer { text-align: center; padding: 20px; background: #f8f9fa; border-top: 1px solid #eee; }
            .alert { padding: 10px; background: #fee; color: #c33; border-radius: 5px; margin-bottom: 15px; }
        </style>
    </head>
    <body>
        <div class="login-box">
            <div class="login-header">
                <h1>🚗 Suvtekin Auto</h1>
                <p>Панель управления автосалоном</p>
            </div>
            
            <div class="login-form">
                <form method="POST">
                    <div class="form-group">
                        <label for="username">Логин</label>
                        <input type="text" id="username" name="username" required value="muha">
                    </div>
                    
                    <div class="form-group">
                        <label for="password">Пароль</label>
                        <input type="password" id="password" name="password" required value="muhamed">
                    </div>
                    
                    <button type="submit" class="login-btn">Войти в систему</button>
                </form>
            </div>
            
            <div class="login-footer">
                <p>Тестовые данные: <strong>muha</strong> / <strong>muhamed</strong></p>
            </div>
        </div>
    </body>
    </html>
    '''

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/health')
def health_check():
    return jsonify({
        'status': 'ok',
        'service': 'Suvtekin Auto',
        'bot_status': 'running' if hasattr(app, 'bot_running') else 'stopped',
        'timestamp': datetime.utcnow().isoformat()
    })

@app.route('/api/stats')
@login_required
def api_stats():
    stats = {
        'total_cars': Car.query.count(),
        'active_cars': Car.query.filter_by(is_active=True).count(),
        'total_orders': Order.query.count(),
        'new_orders': Order.query.filter_by(status='new').count()
    }
    return jsonify(stats)

# Telegram бот
def telegram_bot():
    """Функция запуска Telegram бота"""
    try:
        from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
        from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
        
        # Создаем приложение бота
        app_bot = Application.builder().token(TELEGRAM_TOKEN).build()
        
        async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
            user = update.effective_user
            welcome_text = (
                f"🚗 *Добро пожаловать в Suvtekin Auto!*\n\n"
                f"Привет, {user.first_name}!\n\n"
                f"*Доступные команды:*\n"
                f"• /start - Начало работы\n"
                f"• /help - Помощь\n"
                f"• /cars - Все автомобили\n"
                f"• /categories - Ценовые категории\n\n"
                f"*Цены в долларах ($)*\n"
                f"*Пробег в километрах (км)*"
            )
            
            keyboard = [
                [InlineKeyboardButton("🚗 Смотреть авто", callback_data="show_cars")],
                [InlineKeyboardButton("💰 Ценовые категории", callback_data="show_categories")],
            ]
            
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                welcome_text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
        
        async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
            help_text = (
                "*📋 Помощь по боту Suvtekin Auto*\n\n"
                "*Основные команды:*\n"
                "• /cars - Показать все доступные автомобили\n"
                "• /categories - Фильтр по ценовым категориям\n\n"
                "*Как заказать:*\n"
                "1. Найдите автомобиль через /cars или /categories\n"
                "2. Нажмите кнопку '📞 Заказать' под нужным авто\n"
                "3. Следуйте инструкциям бота\n\n"
                "*Информация:*\n"
                "• Все цены указаны в долларах ($)\n"
                "• Пробег указан в километрах (км)"
            )
            
            await update.message.reply_text(help_text, parse_mode='Markdown')
        
        async def show_cars(update: Update, context: ContextTypes.DEFAULT_TYPE):
            with app.app_context():
                cars = Car.query.filter_by(is_active=True).order_by(Car.created_at.desc()).limit(10).all()
                
                if not cars:
                    await update.message.reply_text("🚗 *Автомобили не найдены*", parse_mode='Markdown')
                    return
                
                await update.message.reply_text(f"*Найдено {len(cars)} автомобилей:*", parse_mode='Markdown')
                
                for car in cars:
                    await send_car_info(update, context, car)
        
        async def show_categories(update: Update, context: ContextTypes.DEFAULT_TYPE):
            with app.app_context():
                categories = PriceCategory.query.filter_by(is_active=True).all()
                
                if not categories:
                    await update.message.reply_text("Ценовые категории не настроены.")
                    return
                
                keyboard = []
                for category in categories:
                    car_count = Car.query.filter(
                        Car.price_category == category.name,
                        Car.is_active == True
                    ).count()
                    
                    button_text = f"{category.name} ({car_count} авто)"
                    keyboard.append([InlineKeyboardButton(button_text, callback_data=f"cat_{category.id}")])
                
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await update.message.reply_text(
                    "*💰 Выберите ценовую категорию:*\n\n"
                    "Все цены указаны в долларах ($)",
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
        
        async def send_car_info(update: Update, context: ContextTypes.DEFAULT_TYPE, car: Car):
            """Отправить информацию об автомобиле"""
            car_info = (
                f"*🚗 {car.title}*\n\n"
                f"*💰 Цена:* `${car.price_usd:,.0f}`\n"
                f"*📏 Пробег:* `{car.mileage_km:,} км`\n"
                f"*🏭 Марка:* {car.brand}\n"
                f"*📅 Год:* {car.year}\n"
                f"*⛽ Топливо:* {car.fuel_type}\n"
                f"*⚙️ КПП:* {car.transmission}\n"
                f"*🎨 Цвет:* {car.color}\n"
                f"*🔧 Двигатель:* {car.engine_capacity} л\n\n"
                f"*📝 Описание:*\n{car.description}\n\n"
                f"*🏷️ Категория:* {car.price_category}"
            )
            
            keyboard = [
                [
                    InlineKeyboardButton("📞 Заказать", callback_data=f"order_{car.id}"),
                    InlineKeyboardButton("ℹ️ Подробнее", callback_data=f"info_{car.id}")
                ]
            ]
            
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            try:
                if car.photo_url:
                    await context.bot.send_photo(
                        chat_id=update.effective_chat.id,
                        photo=car.photo_url,
                        caption=car_info,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                else:
                    await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text=car_info,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
            except Exception as e:
                logger.error(f"Ошибка отправки информации об авто: {e}")
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=car_info,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
        
        async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
            """Обработчик нажатий на кнопки"""
            query = update.callback_query
            await query.answer()
            
            data = query.data
            
            if data == "show_cars":
                await show_cars(update, context)
            
            elif data == "show_categories":
                await show_categories(update, context)
            
            elif data.startswith('cat_'):
                category_id = int(data.split('_')[1])
                
                with app.app_context():
                    category = PriceCategory.query.get(category_id)
                    if category:
                        cars = Car.query.filter(
                            Car.price_usd >= category.min_price_usd,
                            Car.price_usd <= category.max_price_usd,
                            Car.is_active == True
                        ).all()
                        
                        if cars:
                            await query.message.reply_text(
                                f"*🚗 Автомобили в категории {category.name}:*\n\n"
                                f"Ценовой диапазон: `${category.min_price_usd:,.0f}` - `${category.max_price_usd:,.0f}`",
                                parse_mode='Markdown'
                            )
                            
                            for car in cars[:5]:
                                await send_car_info(update, context, car)
                            
                            if len(cars) > 5:
                                await query.message.reply_text(
                                    f"*И еще {len(cars) - 5} автомобилей...*\n"
                                    f"Используйте /cars чтобы увидеть все",
                                    parse_mode='Markdown'
                                )
                        else:
                            await query.message.reply_text(
                                f"*В категории {category.name} пока нет автомобилей.*",
                                parse_mode='Markdown'
                            )
            
            elif data.startswith('order_'):
                car_id = int(data.split('_')[1])
                await start_order(update, context, car_id)
            
            elif data.startswith('info_'):
                car_id = int(data.split('_')[1])
                await show_car_details(update, context, car_id)
        
        async def start_order(update: Update, context: ContextTypes.DEFAULT_TYPE, car_id: int):
            """Начать процесс заказа"""
            with app.app_context():
                car = Car.query.get(car_id)
                if not car:
                    await update.callback_query.message.reply_text("❌ Автомобиль не найден!")
                    return
                
                context.user_data['ordering_car_id'] = car_id
                context.user_data['order_step'] = 'name'
                
                await update.callback_query.message.reply_text(
                    f"*📝 Заказ автомобиля:* {car.title}\n"
                    f"*💰 Цена:* `${car.price_usd:,.0f}`\n\n"
                    f"Пожалуйста, *введите ваше ФИО*:",
                    parse_mode='Markdown'
                )
        
        async def show_car_details(update: Update, context: ContextTypes.DEFAULT_TYPE, car_id: int):
            """Показать детальную информацию об автомобиле"""
            with app.app_context():
                car = Car.query.get(car_id)
                if not car:
                    await update.callback_query.message.reply_text("❌ Автомобиль не найден!")
                    return
                
                details = (
                    f"*🔍 Детальная информация*\n\n"
                    f"*🚗 {car.title}*\n\n"
                    f"*Технические характеристики:*\n"
                    f"• *Марка:* {car.brand}\n"
                    f"• *Модель:* {car.model}\n"
                    f"• *Год выпуска:* {car.year}\n"
                    f"• *Пробег:* {car.mileage_km:,} км\n"
                    f"• *Двигатель:* {car.engine_capacity} л\n"
                    f"• *Топливо:* {car.fuel_type}\n"
                    f"• *КПП:* {car.transmission}\n"
                    f"• *Цвет:* {car.color}\n\n"
                    f"*Описание:*\n{car.description}\n\n"
                    f"*Для заказа нажмите кнопку '📞 Заказать'*"
                )
                
                await update.callback_query.message.reply_text(details, parse_mode='Markdown')
        
        async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
            """Обработчик текстовых сообщений (для заказов)"""
            user_data = context.user_data
            
            if 'ordering_car_id' in user_data and 'order_step' in user_data:
                car_id = user_data['ordering_car_id']
                step = user_data['order_step']
                
                with app.app_context():
                    car = Car.query.get(car_id)
                    if not car:
                        await update.message.reply_text("❌ Ошибка: автомобиль не найден!")
                        user_data.clear()
                        return
                    
                    if step == 'name':
                        # Шаг 1: Получаем ФИО
                        user_data['full_name'] = update.message.text
                        user_data['order_step'] = 'phone'
                        
                        await update.message.reply_text(
                            f"👤 *ФИО принято:* {update.message.text}\n\n"
                            f"Теперь *введите ваш номер телефона* для связи:",
                            parse_mode='Markdown'
                        )
                    
                    elif step == 'phone':
                        # Шаг 2: Получаем телефон
                        user_data['phone'] = update.message.text
                        
                        # Создаем заказ
                        order = Order(
                            car_id=car_id,
                            telegram_user_id=str(update.effective_user.id),
                            telegram_username=update.effective_user.username,
                            telegram_first_name=update.effective_user.first_name,
                            telegram_last_name=update.effective_user.last_name,
                            full_name=user_data['full_name'],
                            phone=user_data['phone'],
                            status='new',
                            created_at=datetime.utcnow()
                        )
                        
                        db.session.add(order)
                        db.session.commit()
                        
                        # Очищаем данные пользователя
                        user_data.clear()
                        
                        # Отправляем подтверждение пользователю
                        await update.message.reply_text(
                            "✅ *Заявка успешно отправлена!*\n\n"
                            "🎉 Спасибо за ваш заказ!\n"
                            "📞 Наш менеджер свяжется с вами в ближайшее время.\n\n"
                            "*Детали заказа:*\n"
                            f"• Автомобиль: {car.title}\n"
                            f"• Цена: `${car.price_usd:,.0f}`\n"
                            f"• Ваше имя: {order.full_name}\n"
                            f"• Телефон: {order.phone}\n\n"
                            "⏰ Время обработки: 15-30 минут",
                            parse_mode='Markdown'
                        )
                        
                        # Отправляем уведомление админу
                        await notify_admin(order, car)
        
        async def notify_admin(order: Order, car: Car):
            """Уведомление администратора о новом заказе"""
            try:
                admin_message = (
                    f"📥 *НОВЫЙ ЗАКАЗ #{order.id}*\n\n"
                    f"*Автомобиль:* {car.title}\n"
                    f"*Цена:* `${car.price_usd:,.0f}`\n"
                    f"*Пробег:* {car.mileage_km:,} км\n\n"
                    f"*Клиент:* {order.full_name}\n"
                    f"*Телефон:* {order.phone}\n"
                    f"*Telegram:* @{order.telegram_username or 'нет'}\n"
                    f"*ID:* {order.telegram_user_id}\n\n"
                    f"*Дата:* {order.created_at.strftime('%d.%m.%Y %H:%M')}\n"
                    f"*Статус:* {order.status}"
                )
                
                await app_bot.bot.send_message(
                    chat_id=TELEGRAM_ADMIN_ID,
                    text=admin_message,
                    parse_mode='Markdown'
                )
                
                logger.info(f"✅ Отправлено уведомление админу о заказе #{order.id}")
                
            except Exception as e:
                logger.error(f"❌ Ошибка отправки уведомления админу: {e}")
        
        # Регистрация обработчиков
        app_bot.add_handler(CommandHandler("start", start))
        app_bot.add_handler(CommandHandler("help", help_command))
        app_bot.add_handler(CommandHandler("cars", show_cars))
        app_bot.add_handler(CommandHandler("categories", show_categories))
        app_bot.add_handler(CallbackQueryHandler(button_callback))
        app_bot.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
        
        # Запуск бота
        logger.info("🤖 Запуск Telegram бота...")
        app.bot_running = True
        app_bot.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в Telegram боте: {str(e)}")
        app.bot_running = False
        # Перезапуск через 30 секунд
        time.sleep(30)
        telegram_bot()

def start_bot_thread():
    """Запуск бота в отдельном потоке"""
    bot_thread = threading.Thread(target=telegram_bot, name="TelegramBot", daemon=True)
    bot_thread.start()
    app.bot_thread = bot_thread
    logger.info("🤖 Telegram бот запущен в отдельном потоке")

# Инициализируем базу данных
init_database()

# Запускаем бота при старте
start_bot_thread()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    logger.info(f"🚀 Запуск Suvtekin Auto на порту {port}")
    logger.info(f"🔗 Админка: http://localhost:{port}/admin")
    logger.info(f"🔑 Логин: muha, Пароль: muhamed")
    logger.info(f"🤖 Telegram бот: @suvtekinn_bot")
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
