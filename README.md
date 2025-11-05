# Find a Car - MVP

Aplicación web para buscar coches y recibir recomendaciones basadas en historial y características de los vehículos.

---

## 📂 Estructura del proyecto

```
Find_a_Car/
├─ app.py
├─ models.py
├─ data/
│ └─ autos_20102025.json
├─ templates/
│ └─ index.html, car_detail.html, ...
├─ static/
├─ venv/
├─ docker-compose.yml
└─ README.md
```

---

## ⚙️ Requisitos

- Python 3.10+
- Docker & Docker Compose
- Opcionalmente, un editor como VSCode

---

## 🐳 Levantar con Docker (recomendado)

1.  Construir y levantar servicios:

    ```bash
    docker compose up --build
    ```

2.  Esto levantará:
    * **Servicio `db`**: PostgreSQL con base de datos `findacar`
    * **Servicio `web`**: Flask app

3.  Acceder a la aplicación:
    ```
    http://localhost:5000
    ```

4.  Detener:
    ```bash
    docker compose down
    ```

**Nota**: la base de datos se guarda en un volumen de Docker (`db_data`), así que los datos se mantienen aunque pares el contenedor.

---

## Levantar con Flask localmente

Solo recomendable si tienes PostgreSQL local configurado y quieres probar sin Docker.

1.  Activar entorno virtual:

    > Linux
    ```bash
    python -m venv .venv
    source venv/bin/activate
    ```
    
    > Windows
     ```bash
    python -m venv venv
    venv\Scripts\activate
    ```

3.  Instalar dependencias:

    ```bash
    pip install -r requirements.txt
    ```

    <br/>

    > Si no existe `requirements.txt`, puedes instalar manualmente:

    ```bash
    pip install Flask Flask-SQLAlchemy pandas scikit-learn numpy
    ```

5.  Configurar la base de datos en `.env` o directamente en `app.py`:

    ```
    SQLALCHEMY_DATABASE_URI=postgresql://findacar:findacar_pwd@localhost:5432/findacar
    SECRET_KEY=tu_clave_secreta
    ```

    **OJO**: La DB debe existir y contener los datos cargados desde `autos_20102025.json`.

6.  Levantar la app:

    ```bash
    python app.py
    ```

7.  Acceder:

    ```
    http://localhost:5000
    ```

Sin Docker, si la DB no está levantada localmente, la aplicación fallará.

---

## 🔧 Uso

* Filtrar coches por precio, km, año, combustible, marca y ordenar resultados.
* Ver detalle de un coche y ver recomendaciones basadas en historial y características similares.
* Registro/Login para guardar historial de búsquedas y acciones del usuario.

---

## 📝 Notas

* La recomendación de coches se basa en características numéricas (Precio, Kilómetros, Año, Potencia\_kW) usando *cosine similarity*.
* Para pruebas locales rápidas sin Docker, es posible usar SQLite, pero algunas funciones pueden no reflejar el comportamiento final.

---

## Comandos útiles

```bash
# Ver logs de la app
docker compose logs -f web

# Acceder a la DB
docker compose exec db psql -U findacar -d findacar

# Ejecutar script de Python en el contenedor
docker compose exec web python app.py
