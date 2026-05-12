from flask import Flask
from app.src.config import configure_logging
from .src.views import webhook_blueprint


def create_app():
    app = Flask(__name__)

    configure_logging()

    app.register_blueprint(webhook_blueprint)

    return app
