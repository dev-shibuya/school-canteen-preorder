from flask import Flask, jsonify
from flask_cors import CORS

from .config import Config
from .routes.admin_routes import admin_bp
from .routes.auth_routes import auth_bp
from .routes.menu_routes import menu_bp
from .routes.order_routes import order_bp
from .routes.payment_routes import payment_bp
from .routes.staff_routes import staff_bp


def create_app() -> Flask:
    """Create and configure the Flask REST API application."""
    app = Flask(__name__)
    app.config.from_object(Config)

    raw_origins = app.config["FRONTEND_ORIGIN"]
    origins = (
        [o.strip() for o in raw_origins.split(",") if o.strip()]
        if isinstance(raw_origins, str) and "," in raw_origins
        else raw_origins
    )

    CORS(
        app,
        resources={r"/api/*": {"origins": origins}},
        supports_credentials=True,
    )

    # Register API blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(menu_bp)
    app.register_blueprint(order_bp)
    app.register_blueprint(payment_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(admin_bp)

    @app.get("/api/health")
    def health_check():
        """Verify that the Flask server is running and env config is loaded."""
        supabase_configured = bool(
            app.config["SUPABASE_URL"]
            and "your-project-ref" not in app.config["SUPABASE_URL"]
            and app.config["SUPABASE_SERVICE_ROLE_KEY"]
        )
        return jsonify(
            {
                "status": "ok",
                "service": "School Canteen Digital Pre-Ordering API",
                "environment": app.config["FLASK_ENV"],
                "supabase_configured": supabase_configured,
            }
        ), 200

    @app.errorhandler(404)
    def handle_404(_err):
        return jsonify({"ok": False, "error": "API endpoint not found."}), 404

    @app.errorhandler(405)
    def handle_405(_err):
        return jsonify({"ok": False, "error": "HTTP method not allowed."}), 405

    @app.errorhandler(500)
    def handle_500(_err):
        return jsonify({"ok": False, "error": "Internal server error."}), 500

    return app
