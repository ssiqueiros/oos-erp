"""
Carga municipios desde un CSV con columnas: c_Municipio, c_Estado, Descripción.

El c_Estado del CSV usa códigos SAT/CFDI (3 letras: AGU, BCN, NLE, CMX...).
Los códigos de Estado en OOS son abreviaciones comunes (AGS, BC, NL, CDMX...).
Este comando hace el mapeo SAT -> OOS internamente.

Idempotente: usa la constraint UNIQUE (estado, codigo) para no duplicar.

Uso:
    docker compose exec web python manage.py cargar_municipios
    docker compose exec web python manage.py cargar_municipios docs/temps/municipios.csv
"""

import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.generales.models import Estado, Municipio

SAT_A_OOS = {
    "AGU": "AGS",
    "BCN": "BC",
    "BCS": "BCS",
    "CAM": "CAM",
    "CHH": "CHIH",
    "CHP": "CHIS",
    "CMX": "CDMX",
    "COA": "COAH",
    "COL": "COL",
    "DUR": "DGO",
    "GRO": "GRO",
    "GUA": "GTO",
    "HID": "HGO",
    "JAL": "JAL",
    "MEX": "MEX",
    "MIC": "MICH",
    "MOR": "MOR",
    "NAY": "NAY",
    "NLE": "NL",
    "OAX": "OAX",
    "PUE": "PUE",
    "QUE": "QRO",
    "ROO": "QROO",
    "SIN": "SIN",
    "SLP": "SLP",
    "SON": "SON",
    "TAB": "TAB",
    "TAM": "TAMS",
    "TLA": "TLAX",
    "VER": "VER",
    "YUC": "YUC",
    "ZAC": "ZAC",
}


class Command(BaseCommand):
    help = "Carga municipios desde un CSV (idempotente)."

    def add_arguments(self, parser) -> None:
        default_path = str(Path(settings.BASE_DIR) / "docs" / "temps" / "municipios.csv")
        parser.add_argument(
            "csv_path",
            nargs="?",
            default=default_path,
            help=f"Ruta del CSV (default: {default_path})",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        csv_path = Path(options["csv_path"])
        if not csv_path.exists():
            raise CommandError(f"No existe el archivo: {csv_path}")

        # Cargar Estados existentes a un dict {codigo_oos: Estado}
        estados_por_codigo = {e.codigo: e for e in Estado.objects.all()}
        if not estados_por_codigo:
            raise CommandError(
                "No hay Estados cargados. Ejecuta primero `cargar_fixtures_iniciales`."
            )

        # Cargar combinaciones (estado_id, codigo) ya existentes para idempotencia
        existentes = set(Municipio.objects.values_list("estado_id", "codigo"))

        nuevos: list[Municipio] = []
        codigos_sat_desconocidos: set[str] = set()
        filas_leidas = 0

        with csv_path.open(encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                filas_leidas += 1
                codigo_municipio = (row.get("c_Municipio") or "").strip()
                codigo_estado_sat = (row.get("c_Estado") or "").strip()
                nombre = (row.get("Descripción") or "").strip()

                if not codigo_municipio or not codigo_estado_sat or not nombre:
                    self.stdout.write(
                        self.style.WARNING(f"  Fila {filas_leidas}: incompleta, saltada")
                    )
                    continue

                codigo_estado_oos = SAT_A_OOS.get(codigo_estado_sat)
                if codigo_estado_oos is None:
                    codigos_sat_desconocidos.add(codigo_estado_sat)
                    continue

                estado = estados_por_codigo.get(codigo_estado_oos)
                if estado is None:
                    self.stdout.write(
                        self.style.WARNING(
                            f"  Estado OOS '{codigo_estado_oos}' no existe en BD, saltado"
                        )
                    )
                    continue

                if (estado.id, codigo_municipio) in existentes:
                    continue

                nuevos.append(Municipio(estado=estado, codigo=codigo_municipio, nombre=nombre))

        if codigos_sat_desconocidos:
            self.stdout.write(
                self.style.WARNING(
                    f"  Códigos SAT desconocidos (no mapeados): {sorted(codigos_sat_desconocidos)}"
                )
            )

        if nuevos:
            Municipio.objects.bulk_create(nuevos, batch_size=500)

        self.stdout.write(
            self.style.SUCCESS(
                f"  Municipios: {len(nuevos)} creados, "
                f"{filas_leidas - len(nuevos) - len(codigos_sat_desconocidos)} ya existían o saltados"
            )
        )
