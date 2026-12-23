# Especificación de Ingeniería y Plan de Proyecto — DistriCloud (ERP Cloud para Distribuidora)

> [!NOTE]
> Este documento es un **Backlog Ágil y documento vivo** (no una versión definitiva ni rígida): aplicamos la trazabilidad de `-SmartPantry` (`HU`, `RF`, `RN`, `RNF`), pero desplegando en la **nube desde el inicio** para probar el sistema en funcionamiento real e ir adaptando o cambiando funcionalidades sobre la marcha.

---

## 1. Contexto del Negocio
Emprendimiento dedicado a la **distribución de productos a kioscos y comercios**, operado **100 % en la nube (estilo Odoo)** para que los socios puedan acceder desde distintas computadoras y ciudades:
- **Un único depósito físico de stock** contabilizado siempre en **unidades base**, con posibilidad de configurar unidades por bulto y aplicar **promociones/descuentos por bulto**.
- **Módulos diferenciados pero con el mismo flujo simple (Compras vs. Ventas):** el sistema distingue claramente los **Pedidos de Compra** de los **Pedidos de Venta** en pantallas, tablas y reportes separados, pero ambos comparten una operatoria uniforme y sin vueltas:
  - **Pedidos de Compra (a Proveedores):** usan precio de costo; pasan de `CONFIRMADO` a `ENTREGADO` (**suman stock**) y sus pagos generan **egresos** en Caja.
  - **Pedidos de Venta (a Clientes/Kioscos):** usan precio de venta y descuentos; pasan de `CONFIRMADO` a `ENTREGADO` (**descuentan stock**) y sus cobros generan **ingresos** en Caja (impactando la cuenta corriente del cliente).

---

## 2. Historias de Usuario Principales (`HU`)

| Código | Rol | Historia de Usuario |
| :--- | :--- | :--- |
| `HU-01` | Socio / Admin | Como socio, quiero gestionar el catálogo de productos con su costo, margen sugerido, precio de venta, unidades por bulto y descuento por bulto para mantener los precios actualizados sin perder rentabilidad. |
| `HU-02` | Socio | Como socio, quiero registrar pedidos de compra a proveedores con el mismo flujo simple que las ventas (estado inicial → entregado que agrega stock, y pagos asociados) sin distinguir modalidades. |
| `HU-03` | Socio | Como socio, quiero que al cargar una compra con un nuevo costo el sistema me permita recalcular el precio de venta según el margen configurado o ajustarlo manualmente. |
| `HU-04` | Socio / Preventista | Como socio, quiero levantar pedidos de venta para los kioscos, aplicar descuentos por bulto o promociones y luego marcar su entrega para descontar el stock en el momento real en que sale la mercadería. |
| `HU-05` | Socio / Cobrador | Como socio, quiero registrar cobros totales, pagos parciales o saldos en cuenta corriente asociados a los pedidos de cada cliente, eligiendo a qué caja/cuenta ingresa el dinero. |
| `HU-06` | Socio | Como socio, quiero registrar gastos operativos (combustible, fletes, bolsas, insumos) y transferencias entre cajas para que el arqueo refleje la plata real disponible en efectivo y cuentas digitales. |
| `HU-07` | Socio / Admin | Como socio, quiero consultar paneles e informes claros de cuentas corrientes, ganancia neta real, cajas, valorización de stock y rankings de ventas para tomar decisiones rápidas desde cualquier ciudad. |

---

## 3. Requerimientos Funcionales (`RF`)

### Módulo 1: Usuarios y Seguridad
- **`RF-01` Autenticación y sesiones:** Inicio de sesión con email y contraseña (JWT), permitiendo acceso simultáneo desde distintas computadoras/ciudades.
- **`RF-02` Trazabilidad de usuario:** Todo pedido, cobro, compra, gasto o ajuste de stock guarda qué usuario lo registró y la fecha/hora UTC.

### Módulo 2: Catálogo y Stock
- **`RF-03` Gestión de categorías y productos (alta rápida):** Alta y edición de productos donde **únicamente el `name` (nombre) es obligatorio**: `code` (código ID opcional; si se omite se autogenera correlativo `1`, `2`, `3`...), `category_id` (categoría opcional, permitiendo *"Sin categoría"*), `current_stock` (cantidad disponible, por defecto `0`), **`cost_price_1` y `cost_price_2`** (dos celdas de costo para comparar proveedores), `margin_percent` (% sobre el costo) y `sale_price` (calculado automáticamente a partir del costo + porcentaje, permitiendo redondeo manual).
- **`RF-04` Historial de movimientos de stock (Kardex):** Consulta auditable de cada entrada y salida de mercadería (stock inicial, recepción de compra, entrega de venta o ajuste manual).

### Módulo 3: Proveedores y Compras
- **`RF-05` Agenda de proveedores:** Registro de proveedores con nombre, contacto, teléfono y notas.
- **`RF-06` Pedidos de compra simétricos a ventas:** Creación de pedidos de compra con ítems, cantidades y costo unitario, compartiendo el mismo flujo de estados que ventas:
  - *Estado del pedido/entrega:* `CONFIRMADO` (estado inicial) → `ENTREGADO` (agrega la mercadería al stock) o `CANCELADO`.
  - *Estado de pago:* `PENDIENTE` → `PARCIAL` → `PAGADO` (resta dinero de la caja elegida en el momento en que se pague).
- **`RF-07` Actualización asistida de precios:** Al confirmar una compra donde el costo unitario difiere del actual, permitir actualizar el `precio_costo` del producto y recalcular su `precio_venta` usando su `% de margen` (o definir un precio manual).

### Módulo 4: Clientes, Ventas, Entregas y Cuenta Corriente
- **`RF-08` Cartera de clientes (Kioscos):** Registro de clientes con nombre del comercio, responsable, dirección/zona, teléfono y saldo actual en cuenta corriente.
- **`RF-09` Ciclo de pedido de venta:** Creación de pedidos en estado `CONFIRMADO` (preventa levantada), con cálculo automático de subtotales y sugerencia de descuento cuando la cantidad alcanza múltiplos de `unidades_por_bulto` (editable por línea).
- **`RF-10` Gestión de entregas:** Cambio de estado del pedido (`CONFIRMADO` → `ENTREGADO` o `CANCELADO`), descontando la mercadería del stock al pasar a `ENTREGADO`.
- **`RF-11` Cobranzas y pagos parciales:** Registro de uno o múltiples cobros sobre un pedido (o pago a cuenta corriente del cliente), actualizando automáticamente el saldo pagado, el saldo pendiente de la factura (`PENDIENTE`, `PARCIAL`, `PAGADO`) y el saldo deudor total del cliente.

### Módulo 5: Cajas y Gastos
- **`RF-12` Cuentas / Cajas de dinero:** Soporte para múltiples cajas configurables (ej. *Caja Efectivo*, *Mercado Pago / Transferencias*, *Efectivo Socio B*) con saldo calculado y auditable.
- **`RF-13` Gastos operativos y movimientos internos:** Registro de gastos categorizados (Flete, Combustible, Papelería, Otros) asociados a una caja, y transferencias entre cajas propias (ej. depositar efectivo en cuenta digital).

### Módulo 6: Informes y Tablero de Control
- **`RF-14` Informe de Cuentas Corrientes:** Listado de clientes con deuda activa, detalle de facturas impagas o pagadas parcialmente y antigüedad del saldo.
- **`RF-15` Informe de Ganancia Neta Real:** Cálculo por rango de fechas de:
  $$\text{Ganancia Neta} = \text{Ventas Entregadas} - \text{Costo Histórico de Mercadería Vendida} - \text{Gastos Operativos}$$
- **`RF-16` Estado y Arqueo de Cajas:** Saldo actual por cada caja/cuenta y libro diario de ingresos (cobros) y egresos (pagos a proveedores y gastos).
- **`RF-17` Valorización y Alertas de Stock:** Capital total invertido en mercadería (a precio de costo y valor potencial de venta) y listado de productos con `stock_actual <= stock_minimo`.
- **`RF-18` Rankings Comerciales:** Top productos por unidades vendidas y por ganancia generada, y top clientes por facturación.

---

## 4. Reglas de Negocio Críticas (`RN`)

- **`RN-01` Snapshot de costo histórico en ventas:** Cada línea de un pedido de venta (`SaleOrderLine`) debe almacenar el `unit_cost_snapshot` vigente al momento de la venta. Si el proveedor aumenta los precios la semana siguiente, la ganancia calculada de las ventas anteriores **jamás se altera**.
- **`RN-02` Simetría e independencia Entrega vs. Pago (Compras y Ventas):** Tanto `PurchaseOrder` como `SaleOrder` comparten los mismos estados (`OrderDeliveryStatus`: `CONFIRMADO` → `ENTREGADO` / `CANCELADO`, y `PaymentStatus`: `PENDIENTE` → `PARCIAL` → `PAGADO`). Al pasar a `ENTREGADO`, la compra suma stock y la venta resta stock, independientemente de cuándo se registren sus pagos.
- **`RN-03` Inmutabilidad del stock directo:** El campo `stock_actual` de un producto nunca se pisa arbitrariamente; solo cambia como resultado de un `StockMovement` registrado dentro de una transacción de base de datos.
- **`RN-04` Integridad monetaria en Cajas:** Todo cobro de cliente, pago a proveedor o gasto operativo genera obligatoriamente un `CashMovement` vinculado a una `CashAccount` dentro de la misma transacción ACID, usando tipo numérico exacto (`Numeric(12, 2)`), nunca punto flotante (`float`).
- **`RN-05` Validación de stock en entrega:** No se puede marcar un pedido como `ENTREGADO` si algún ítem supera el `stock_actual` disponible (salvo ajuste previo de inventario).
- **`RN-06` Stock unificado en unidades base:** Aunque se aplique una promo por bulto (ej. comprando 12 unidades), el descuento de stock se registra siempre en unidades individuales (`-12`) para evitar inconsistencias entre cajas abiertas y cerradas.

---

## 5. Requerimientos No Funcionales (`RNF`)

- **`RNF-01` Arquitectura Cloud Costo Cero (\$0/mes):** Despliegue web accesible desde cualquier navegador usando Free Tiers (Angular en Vercel/Cloudflare Pages, FastAPI en Render/Koyeb, PostgreSQL en Supabase/Neon).
- **`RNF-02` Calidad y Pruebas Automatizadas:** Cobertura de pruebas unitarias **≥ 75 %** en las capas `domain` y `application` con `pytest` + `pytest-cov`, y pruebas unitarias de componentes/servicios en Angular con `Vitest`.
- **`RNF-03` Integración Continua (CI):** Pipeline en GitHub Actions que verifique tipado/linting (`ruff`, `mypy`/`pyright`), tests de backend y build/tests de Angular en cada Pull Request hacia `main`.
- **`RNF-04` Seguridad y Portfolio Público:** Repositorio público en GitHub sin credenciales expuestas (`.env` excluido, configuración tipada con `pydantic-settings`), contraseñas hasheadas con `argon2`/`bcrypt` y script de datos ficticios (`seed_demo.py`) para demostraciones de portfolio.

---

## 6. Modelo de Dominio Preliminar

```mermaid
classDiagram
    class User {
        +UUID id
        +string full_name
        +string email
        +string password_hash
        +UserRole role
        +bool is_active
    }

    class Category {
        +UUID id
        +string name
    }

    class Product {
        +UUID id
        +string sku
        +string name
        +UUID category_id
        +Decimal cost_price
        +Decimal margin_percent
        +Decimal sale_price
        +int current_stock
        +int min_stock
        +int? units_per_pack
        +Decimal? pack_discount_percent
        +bool is_active
    }

    class StockMovement {
        +UUID id
        +UUID product_id
        +StockMovementType movement_type
        +int quantity_delta
        +int resulting_stock
        +string? reference_type
        +UUID? reference_id
        +UUID created_by_id
        +datetime occurred_at
    }

    class Supplier {
        +UUID id
        +string name
        +string? phone
        +string? notes
    }

    class PurchaseOrder {
        +UUID id
        +UUID supplier_id
        +OrderDeliveryStatus delivery_status
        +PaymentStatus payment_status
        +Decimal total_amount
        +Decimal paid_amount
        +datetime created_at
    }

    class PurchaseOrderLine {
        +UUID id
        +UUID purchase_order_id
        +UUID product_id
        +int quantity
        +Decimal unit_cost
    }

    class Customer {
        +UUID id
        +string business_name
        +string? contact_name
        +string? address
        +string? phone
        +Decimal current_balance
    }

    class SaleOrder {
        +UUID id
        +UUID customer_id
        +OrderDeliveryStatus delivery_status
        +PaymentStatus payment_status
        +Decimal subtotal_amount
        +Decimal discount_amount
        +Decimal total_amount
        +Decimal paid_amount
        +datetime created_at
    }

    class SaleOrderLine {
        +UUID id
        +UUID sale_order_id
        +UUID product_id
        +int quantity
        +Decimal unit_price
        +Decimal discount_percent
        +Decimal unit_cost_snapshot
    }

    class CashAccount {
        +UUID id
        +string name
        +CashAccountType account_type
        +Decimal current_balance
    }

    class CashMovement {
        +UUID id
        +UUID cash_account_id
        +CashMovementType movement_type
        +Decimal amount
        +string category
        +string? description
        +UUID? sale_order_id
        +UUID? purchase_order_id
        +UUID created_by_id
        +datetime occurred_at
    }

    Category "1" --> "*" Product
    Product "1" --> "*" StockMovement
    Supplier "1" --> "*" PurchaseOrder
    PurchaseOrder "1" *-- "*" PurchaseOrderLine
    Product "1" --> "*" PurchaseOrderLine
    Customer "1" --> "*" SaleOrder
    SaleOrder "1" *-- "*" SaleOrderLine
    Product "1" --> "*" SaleOrderLine
    CashAccount "1" --> "*" CashMovement
    SaleOrder "0..1" --> "*" CashMovement : cobros
    PurchaseOrder "0..1" --> "*" CashMovement : pagos
```

---

## 7. Arquitectura en Capas (Mapeo desde SmartPantry a Python + Angular)

Así como en `-SmartPantry` tenían proyectos separados (`Domain`, `Application`, `EntityFrameworkCore`, `HttpApi` y `angular`), organizaremos el monorepo con la misma separación estricta de responsabilidades:

```mermaid
flowchart LR
    UI["angular/ (Frontend SPA)"] --> API["backend/app/api/ (Routers REST & Deps)"]
    API --> APP["backend/app/application/ (Use Cases & DTOs Pydantic)"]
    APP --> DOM["backend/app/domain/ (Entidades, Enums & Reglas RN)"]
    INFRA["backend/app/infrastructure/ (SQLAlchemy, Repositorios & Alembic)"] --> DOM
    INFRA --> APP
    INFRA --> DB[("PostgreSQL")]
```

- **`backend/app/domain/`**: Reglas puras del negocio en Python sin depender de FastAPI ni de SQL (fácil de testear al 100 % en milisegundos).
- **`backend/app/application/`**: Servicios de aplicación / Casos de uso (ej. `DeliverSaleOrderUseCase`, `RegisterCustomerPaymentUseCase`), esquemas DTOs con Pydantic e interfaces de repositorios (`Protocol` / `ABC`).
- **`backend/app/infrastructure/`**: Modelos ORM de SQLAlchemy 2.0, implementación de repositorios, manejo de transacciones (`UnitOfWork`), migraciones con Alembic y seguridad JWT.
- **`backend/app/api/`**: Controladores HTTP livianos de FastAPI (`/api/v1/...`) con documentación OpenAPI/Swagger automática.
- **`angular/`**: Aplicación modular con componentes standalone, guards de autenticación, interceptores JWT y diseño limpio inspirado en la claridad visual de Odoo.

---

## 8. Hoja de Ruta Ágil e Incremental ("En la Nube desde el Día 1")

Para que el sistema funcione **en la nube al estilo Odoo desde el principio** y puedas ir cambiando o puliendo funcionalidades a medida que lo ves en marcha, conectamos el despliegue gratuito en la nube desde el arranque (Despliegue Continuo / CD):

1. **Iteración 0 — Fundación, GitHub CI/CD y Despliegue Cloud Inicial:** Estructura del repo, `CONTRIBUTING.md`, `FastAPI` + `Angular` conectados a **PostgreSQL Cloud (Neon/Supabase)** y publicados gratis online (Render/Koyeb + Vercel). Cada cambio aprobado en `main` actualiza automáticamente tu link en la nube.
2. **Iteración 1 — Login, Catálogo y Stock (`HU-01`):** Acceso web multiusuario, productos (costo, margen, precio, promo por bulto) y Kardex de stock. *Lo probás online y ajustamos lo que haga falta.*
3. **Iteración 2 — Cajas y Motor Simétrico de Pedidos (Compras y Ventas) (`HU-02` a `HU-05`):** Cajas, Proveedores/Clientes y Pedidos con flujo unificado (`CONFIRMADO` → `ENTREGADO` sumando o restando stock + Pagos totales, parciales y cuenta corriente).
4. **Iteración 3 — Gastos Operativos e Informes Gerenciales (`HU-06`, `HU-07`):** Carga de gastos y los 5 informes clave en pantalla.
5. **Iteración 4+ — Evolución Continua:** Cambios y mejoras que surjan del uso real en el negocio + `seed_demo.py` para tu portfolio en GitHub.
