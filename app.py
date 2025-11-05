# app.py
import os
import json
import re
from flask import (
    Flask, render_template, request, abort, current_app,
    session, redirect, url_for, g
)
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.metrics.pairwise import cosine_similarity
from numpy.linalg import norm

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")


def _prepare_similarity(df, features=None):
    if features is None:
        features = ["Precio", "Kilómetros", "Año", "Potencia_kW"]

    X = pd.DataFrame(index=df.index)
    for col in features:
        X[col] = df[col] if col in df.columns else 0

    X = X.fillna(X.mean())
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    sim_matrix = cosine_similarity(X_scaled)
    return X_scaled, sim_matrix, scaler


def load_cars_from_json(json_path):
    if not os.path.exists(json_path):
        raise FileNotFoundError(f"No se encontró {json_path}")

    with open(json_path, "r", encoding="utf-8") as f:
        cars_json = json.load(f)

    data = []
    for car in cars_json:
        detalles = car.get("Details", [])
        km, transm, year, fuel, potencia = (None,) * 5
        if len(detalles) == 5:
            km_str, transm, year_str, fuel, potencia_str = detalles
            km = float(re.sub(r"[^\d]", "", km_str)) if km_str else None
            try:
                year = int(year_str.split("/")[-1]) if year_str else None
            except Exception:
                year = None
            potencia_match = re.search(r"(\d+)\s*kW", potencia_str or "", flags=re.I)
            potencia = float(potencia_match.group(1)) if potencia_match else None

        precio_match = re.search(r"[\d\.]+", car.get("Precio", "0"))
        precio = float(precio_match.group().replace(".", "")) if precio_match else 0

        data.append({
            "Nombre": car.get("Nombre"),
            "Modelo": car.get("Modelo"),
            "Atributos": car.get("Atributos"),
            "Precio": precio,
            "Kilómetros": km,
            "Año": year,
            "Transmisión": transm,
            "Combustible": fuel,
            "Potencia_kW": potencia,
            "image_urls": car.get("image_urls", [])
        })

    df = pd.DataFrame(data)
    df.index = range(len(df))
    return df


def create_app():
    app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR)

    # -----------------------
    # Configuración
    # -----------------------
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
        "SQLALCHEMY_DATABASE_URI",
        "postgresql://findacar:findacar_pwd@db:5432/findacar"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # -----------------------
    # Inicializar DB
    # -----------------------
    from models import db, User, SearchHistory, UserAction
    db.init_app(app)
    app.logger.info("models.db inicializado")

    with app.app_context():
        try:
            db.create_all()
            app.logger.info("Tablas creadas/aseguradas en la BD")
        except Exception as ex:
            app.logger.error(f"No se han podido crear las tablas: {ex}")

    # -----------------------
    # Cargar JSON y preparar similitud
    # -----------------------
    data_dir = os.path.join(BASE_DIR, "data")
    if not os.path.isdir(data_dir):
        raise FileNotFoundError("No existe la carpeta ./data")

    json_files = [f for f in os.listdir(data_dir) if f.startswith("autos_") and f.endswith(".json")]
    if not json_files:
        raise FileNotFoundError("No se encontró ningún JSON de coches en ./data")

    json_files.sort()
    latest_json = json_files[-1]
    json_path = os.path.join(data_dir, latest_json)
    app.logger.info(f"Cargando coches desde {latest_json}")
    df = load_cars_from_json(json_path)

    app.df = df
    FEATURES = ["Precio", "Kilómetros", "Año", "Potencia_kW"]
    X_scaled, sim_matrix, scaler = _prepare_similarity(df, features=FEATURES)
    app.sim_matrix = sim_matrix
    app.sim_features = FEATURES
    app.scaler = scaler
    app.X_scaled = X_scaled

    # -----------------------
    # before_request: cargar usuario en g
    # -----------------------
    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
        else:
            try:
                g.user = User.query.get(user_id)
            except Exception:
                g.user = None

    # -----------------------
    # Helpers
    # -----------------------
    def get_similar_indices(idx, top_n=6):
        df_local = current_app.df
        sim = current_app.sim_matrix
        if idx not in df_local.index:
            return []

        if sim.shape[0] != len(df_local):
            _, new_sim, _ = _prepare_similarity(df_local, features=current_app.sim_features)
            current_app.sim_matrix = new_sim
            sim = new_sim

        pos = df_local.index.get_loc(idx)
        scores = sorted(list(enumerate(sim[pos])), key=lambda x: x[1], reverse=True)
        similares_idx = [df_local.index[i] for i, _ in scores if i != pos][:top_n]
        return similares_idx

    def apply_filters(df_local, args):
        df_filtered = df_local.copy()
        min_price = args.get("min_price", type=float)
        max_price = args.get("max_price", type=float)
        if min_price is not None:
            df_filtered = df_filtered[df_filtered["Precio"] >= min_price]
        if max_price is not None:
            df_filtered = df_filtered[df_filtered["Precio"] <= max_price]

        fuel = args.get("combustible")
        if fuel:
            df_filtered = df_filtered[df_filtered["Combustible"].str.contains(fuel, case=False, na=False)]

        transm = args.get("transmision")
        if transm:
            df_filtered = df_filtered[df_filtered["Transmisión"].str.contains(transm, case=False, na=False)]

        marca = args.get("marca")
        if marca:
            df_filtered = df_filtered[df_filtered["Nombre"].str.contains(marca, case=False, na=False)]

        year_min = args.get("year_min", type=int)
        if year_min:
            df_filtered = df_filtered[df_filtered["Año"].notnull() & (df_filtered["Año"] >= year_min)]

        km_max = args.get("km_max", type=float)
        if km_max is not None:
            df_filtered = df_filtered[df_filtered["Kilómetros"].notnull() & (df_filtered["Kilómetros"] <= km_max)]

        sort_by = args.get("sort_by", "Precio")
        if sort_by == "Precio_desc":
            df_filtered = df_filtered.sort_values(by="Precio", ascending=False)
        else:
            df_filtered = df_filtered.sort_values(by="Precio", ascending=True)

        return df_filtered.head(100)

    # ---- Guardar acciones / historial ----
    def save_search_history_if_logged(user_id, args, result_count):
        if not user_id:
            return
        try:
            sh = SearchHistory(
                user_id=user_id,
                min_price=args.get("min_price", type=float),
                max_price=args.get("max_price", type=float),
                km_max=args.get("km_max", type=float),
                year_min=args.get("year_min", type=int),
                combustible=args.get("combustible"),
                marca=args.get("marca"),
                result_count=result_count
            )
            db.session.add(sh)
            db.session.commit()
        except Exception as e:
            app.logger.error(f"Error guardando SearchHistory: {e}")
            db.session.rollback()

    def record_user_action(user_id, action, car_idx=None):
        if not user_id:
            return
        try:
            from models import UserAction
            ua = UserAction(user_id=user_id, action=action, car_idx=car_idx)
            db.session.add(ua)
            db.session.commit()
        except Exception as e:
            app.logger.error(f"Error guardando UserAction: {e}")
            db.session.rollback()

    def recommend_for_user(user_id, top_n=6):
        if user_id is None:
            return []

        from models import UserAction, SearchHistory
        actions = UserAction.query.filter_by(user_id=user_id, action="view_car").order_by(UserAction.created_at.desc()).limit(20).all()
        df_local = app.df
        features = app.sim_features

        def row_features(idx):
            try:
                row = df_local.loc[idx]
            except Exception:
                return [0.0] * len(features)
            vals = []
            for f in features:
                v = row.get(f)
                vals.append(float(v) if v is not None and not pd.isna(v) else 0.0)
            return vals

        vec = None
        if actions:
            seen_idxs = [a.car_idx for a in actions if a.car_idx is not None and a.car_idx in df_local.index]
            if seen_idxs:
                mat = [row_features(i) for i in seen_idxs]
                vec = list(pd.DataFrame(mat).mean(axis=0).values)
        else:
            shs = SearchHistory.query.filter_by(user_id=user_id).order_by(SearchHistory.created_at.desc()).limit(20).all()
            if shs:
                vals = []
                for f in features:
                    vals.append([])
                for s in shs:
                    p = None
                    if s.min_price and s.max_price:
                        p = (s.min_price + s.max_price) / 2.0
                    elif s.min_price:
                        p = s.min_price
                    elif s.max_price:
                        p = s.max_price
                    km = s.km_max if s.km_max else None
                    yr = s.year_min if s.year_min else None
                    if p is not None:
                        vals[0].append(float(p))
                    if km is not None:
                        vals[1].append(float(km))
                    if yr is not None:
                        vals[2].append(float(yr))
                avg_vec = []
                for arr in vals:
                    avg_vec.append(float(pd.Series(arr).mean()) if arr else 0.0)
                vec = avg_vec

        if vec is None:
            return []

        try:
            v_scaled = app.scaler.transform([vec])[0]
        except Exception:
            _, _, new_scaler = _prepare_similarity(df_local, features=features)
            app.scaler = new_scaler
            v_scaled = app.scaler.transform([vec])[0]

        X_scaled = app.scaler.transform(df_local[features].fillna(0).values)
        if X_scaled.shape[0] != len(df_local):
            X_scaled, _, _ = _prepare_similarity(df_local, features=features)
            X_scaled = app.scaler.transform(df_local[features].fillna(0).values)

        scores = []
        nv = norm(v_scaled)
        if nv == 0:
            return []
        for i, row in enumerate(X_scaled):
            denom = nv * norm(row)
            score = (v_scaled.dot(row) / denom) if denom > 0 else 0.0
            scores.append((i, score))

        scores = sorted(scores, key=lambda x: x[1], reverse=True)
        recommended_idx = [df_local.index[pos] for pos, s in scores]

        viewed_set = set(a.car_idx for a in actions if a.car_idx is not None)
        recommended_idx = [i for i in recommended_idx if i not in viewed_set]

        return recommended_idx[:top_n]

    # -----------------------
    # Rutas
    # -----------------------
    @app.route("/", methods=["GET"])
    def index():
        df_local = current_app.df
        marcas = sorted(df_local["Nombre"].dropna().unique().tolist())
        combustibles = sorted(df_local["Combustible"].dropna().unique().tolist())

        results = None
        if request.args:
            filtered = apply_filters(df_local, request.args)
            filtered = filtered.reset_index()
            results = filtered.to_dict(orient="records")
        elif g.user:
            # Recomendar según historial
            rec_idxs = recommend_for_user(g.user.id, top_n=12)
            if rec_idxs:
                rec_df = df_local.loc[rec_idxs].reset_index()
                results = rec_df.to_dict(orient="records")

        return render_template("index.html", marcas=marcas, combustibles=combustibles, results=results, params=request.args)

    @app.route("/car/<int:idx>", methods=["GET"])
    def car_detail(idx):
        df_local = current_app.df
        if idx not in df_local.index:
            abort(404)
        car = df_local.loc[idx].to_dict()
        if g.get("user"):
            record_user_action(g.user.id, "view_car", car_idx=idx)
        similar_idxs = get_similar_indices(idx, top_n=6)
        similar_cars = df_local.loc[similar_idxs].reset_index().to_dict(orient="records") if similar_idxs else []
        return render_template("car_detail.html", car=car, similar_cars=similar_cars)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip()
            password = request.form.get("password", "")
            errors = []
            if not username or not email or not password:
                errors.append("Rellena todos los campos")
            if not errors and User.query.filter_by(username=username).first():
                errors.append("El usuario ya existe")
            if not errors and User.query.filter_by(email=email).first():
                errors.append("El email ya está registrado")
            if errors:
                return render_template("register.html", errors=errors, form_data={"username": username, "email": email})
            user = User(username=username, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            return redirect(url_for("login"))
        return render_template("register.html", errors=None, form_data={})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = User.query.filter_by(username=username).first()
            if user and user.check_password(password):
                session["user_id"] = user.id
                return redirect(url_for("index"))
            else:
                return render_template("login.html", error="Usuario o contraseña incorrectos")
        return render_template("login.html", error=None)

    @app.route("/logout")
    def logout():
        session.pop("user_id", None)
        return redirect(url_for("index"))

    @app.route("/profile", methods=["GET"])
    def profile():
        if g.user is None:
            return redirect(url_for("login"))
        return render_template("profile.html", user=g.user)

    @app.route("/change-password", methods=["GET", "POST"])
    def change_password():
        if g.user is None:
            return redirect(url_for("login"))
        if request.method == "POST":
            current = request.form.get("current_password", "")
            new = request.form.get("new_password", "")
            new2 = request.form.get("new_password2", "")
            if not current or not new or not new2:
                return redirect(url_for("change_password"))
            if not g.user.check_password(current):
                return redirect(url_for("change_password"))
            if new != new2:
                return redirect(url_for("change_password"))
            g.user.set_password(new)
            db.session.commit()
            return redirect(url_for("profile"))
        return render_template("change_password.html")

    app.get_similar_indices = get_similar_indices
    app.apply_filters = apply_filters
    app.recommend_for_user = recommend_for_user

    return app


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass
    application = create_app()
    application.run(debug=True)
