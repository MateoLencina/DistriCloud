# Flujo de Contribución — DistriCloud

Este repositorio sigue prácticas de Ingeniería de Software inspiradas en flujos profesionales de Integración y Despliegue Continuo (CI/CD).

## Estructura de Ramas
- `main`: rama principal estable; todo cambio que ingresa debe compilar, superar el linter y pasar las pruebas automatizadas con la cobertura mínima exigida. Conectada al despliegue automático en la nube (CD).
- `stg`: rama opcional de pre-producción / validación integral antes de cierres importantes.
- `feature/<numero-issue>-<descripcion-corta>`: ramas de desarrollo para cada Historia de Usuario (`HU`), Requerimiento Funcional (`RF`) o mejora evolutiva (ej. `feature/1-catalogo-productos`).
- `fix/<numero-issue>-<descripcion-corta>`: ramas para corrección de errores detectados en el uso real.

## Convención de Commits (Conventional Commits)
Usamos mensajes cortos, claros y trazables en español o inglés consistente:
- `feat: agregar entidad Product y regla de descuento por bulto (#1)`
- `fix: validar saldo disponible en caja antes de registrar gasto (#12)`
- `test: cubrir casos borde de entregas y stock insuficiente (#4)`
- `docs: actualizar diagrama de dominio y especificacion (#2)`
- `chore: configurar pipeline de GitHub Actions`

## Flujo de Trabajo por Iteración
1. Definir o ajustar el alcance en un **Issue** de GitHub referenciando `HU-xx`, `RF-xx` o `RN-xx`.
2. Crear la rama desde `main` actualizado:
   ```bash
   git checkout main
   git pull origin main
   git checkout -b feature/<issue>-<descripcion>
   ```
3. Desarrollar aplicando **Arquitectura Limpia por Capas** (`domain` → `application` → `infrastructure` → `api` → `angular`) y escribir sus pruebas unitarias/integración.
4. Verificar localmente antes de subir:
   - Backend: `ruff check .` y `pytest` (cobertura ≥ 75 % en `domain` y `application`).
   - Frontend: `npm run build` y `npm test -- --watch=false`.
5. Abrir un **Pull Request (PR)** hacia `main` completando la plantilla y verificando que **GitHub Actions CI** quede en verde.
6. Al fusionar en `main`, la versión en la nube se actualiza automáticamente para probarla en vivo.
