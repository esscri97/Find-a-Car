# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


# useful for handling different item types with a single interface
from itemadapter import ItemAdapter
from scrapy.pipelines.images import ImagesPipeline
from scrapy import Request
import os

class AutoscoutPipeline:
    def process_item(self, item, spider):
        return item


class CustomImagesPipeline(ImagesPipeline):

    def get_media_requests(self, item, info):
        # Enviamos la información del nombre del coche junto a la imagen
        for image_url in item.get("image_urls", []):
            yield Request(image_url, meta={"Nombre": item.get("Nombre")})

    def file_path(self, request, response=None, info=None, *, item=None):
        # Crear subcarpeta con el nombre del coche
        nombre = request.meta.get("Nombre").strip().replace("/", "_").replace("\\", "_")
        image_guid = os.path.basename(request.url).split("?")[0]
        return f"{nombre}/{image_guid}"