import os
from flask import Flask, render_template
from app.routes.auth_routes import auth_bp
from app.routes.inventory_routes import inventory_bp
from app.routes.reservation_routes import reservation_bp


def create_app():
    app = Flask(__name__)

    secret = os.environ.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY environment variable is not set")
    app.secret_key = secret
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    app.register_blueprint(auth_bp, url_prefix="/api")
    app.register_blueprint(inventory_bp, url_prefix="/api")
    app.register_blueprint(reservation_bp, url_prefix="/api")

    @app.route("/")
    @app.route("/dashboard")
    def dashboard():
        return render_template("dashboard.html")

    @app.route("/api/health")
    def health():
        return {"message": "Nursery Inventory API is running"}

    return app


app = create_app()
