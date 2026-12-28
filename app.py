import os

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from config import Config
from models import User, db
from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.gmail import gmail_bp

csrf = CSRFProtect()


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)

    # Google's library refuses plain http. Allow it ONLY for localhost testing.
    redirect = app.config.get("GOOGLE_REDIRECT_URI", "")
    if redirect.startswith("http://localhost") or redirect.startswith("http://127.0.0.1"):
        os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")
    # Google may return extra scopes the user granted earlier; do not fail on that.
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

    db.init_app(app)
    csrf.init_app(app)

    login_manager = LoginManager(app)
    login_manager.login_view = "auth.login"

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    app.register_blueprint(auth_bp)
    app.register_blueprint(gmail_bp)
    app.register_blueprint(dashboard_bp)

    with app.app_context():
        db.create_all()
    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=5000)
