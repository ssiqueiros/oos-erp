"""Paginación global de OOS Sistemas.

Mantiene el default de 50 ítems por página pero acepta `?page_size=N`
del cliente hasta `max_page_size`. Antes de esta clase, el cliente no
podía sobreescribir la paginación: cualquier ?page_size se ignoraba y
el backend siempre devolvía 50. Los grids de Smart.UI necesitan tener
todo el rango filtrado en memoria para que sus filtros por columna y
sort funcionen contra el conjunto completo.
"""

from rest_framework.pagination import PageNumberPagination


class OosPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 50_000
