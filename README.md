# DistriCloud — ERP Cloud para Distribuidoras

Sistema web en la nube (inspirado en la modularidad y claridad visual de **Odoo**) diseñado para la gestión integral de una distribuidora comercial: **Catálogo y Promociones por Bulto, Stock Auditable (Kardex), Pedidos de Compra a Proveedores, Pedidos de Venta a Kioscos/Comercios, Cuenta Corriente, Manejo de Cajas, Gastos Operativos e Informes Gerenciales**.

Desarrollado aplicando prácticas formales de **Ingeniería de Software**:
- Trazabilidad completa de **Historias de Usuario (`HU`)**, **Requerimientos Funcionales (`RF`)** y **Reglas de Negocio (`RN`)** en [`docs/ESPECIFICACION.md`](./docs/ESPECIFICACION.md).
- **Arquitectura Limpia por Capas** (`Domain`, `Application`, `Infrastructure`, `API` + SPA `Angular`).
- **Calidad automatizada:** Linting estático (`Ruff` + `ESLint`), pruebas unitarias y de integración (`Pytest` + `Vitest`) con umbral obligatorio de cobertura **≥ 75 %** en las capas de negocio (`domain` y `application`), validado en cada Pull Request mediante **GitHub Actions CI**.
- **Cloud-Native (\$0/mes Free Tier):** Preparado desde el día 1 para despliegue continuo en **Vercel** (Frontend), **Render / Koyeb** (Backend API) y **Neon / Supabase** (PostgreSQL).

---

## Arquitectura del Sistema

```mermaid
flowchart LR
    UI["angular/ (Angular SPA)"] --> API["backend/app/api/ (FastAPI Routers)"]
    API --> APP["backend/app/application/ (Use Cases & DTOs)"]
    APP --> DOM["backend/app/domain/ (Entidades & Reglas RN)"]
    INFRA["backend/app/infrastructure/ (SQLAlchemy 2.0 & Alembic)"] --> DOM
    INFRA --> APP
    INFRA --> DB[("PostgreSQL Cloud")]
```

---

## Requisitos Previos (Desarrollo Local)

- **Python 3.12+**
- **Node.js 22+** y `npm`
- **PostgreSQL 16+** (local o cadena de conexión gratuita en la nube con Neon / Supabase; para pruebas rápidas locales soporta SQLite por configuración)

---

## Ejecución Local

### 1. Backend (Python + FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```
- API REST disponible en: `http://localhost:8000`
- Documentación interactiva Swagger / OpenAPI: `http://localhost:8000/docs`

### 2. Frontend (Angular)
```powershell
cd angular
npm install
npm start
```
- Aplicación Web disponible en: `http://localhost:4200`

---

## Pruebas Automatizadas y Cobertura

### Backend (`Ruff` + `Pytest` con cobertura en `domain` y `application` ≥ 75 %)
```powershell
cd backend
.\.venv\Scripts\ruff check .
.\.venv\Scripts\pytest
```

### Frontend (`Angular Build` + `Vitest`)
```powershell
cd angular
npm test -- --watch=false
npm run build
```

---

## Documentación de Ingeniería
- [Especificación Ágil (`HU`, `RF`, `RN`, `RNF`) y Modelo de Dominio](./docs/ESPECIFICACION.md)
- [Guía de Contribución y Flujo de Ramas](./CONTRIBUTING.md)
