from datetime import datetime
from pathlib import Path

import scrapy


class AutoscoutSpider(scrapy.Spider):
    name = "autoscout"
    custom_settings = {
        'FEEDS': {
            f'data/autos_{datetime.now():%d%m%Y}.json': {
            # 'data/autos.json': {
                'format': 'json',
                'encoding': 'utf8',
                'indent': 4,
                'overwrite': True,
            }
        },
        'IMAGES_STORE': 'data/imagenes'
    }
    start_urls = [
        "https://www.autoscout24.es/lst",
    ]

    
    def parse(self, response, current_page=None, last_page=None):
        if last_page is None:
            last_page = int(response.css("li.pagination-item button::text")[-1].get())
        
        if current_page is None:
            current_page = int(response.css("button[aria-current='page']::text").get())

        print(f"¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡¡ Last page: {last_page}, Current page: {current_page} !!!!!!!!!!!!!!!!!")

        # class ListItem_wrapper__TxHWu
        for car_article in response.css("article div.ListItem_wrapper__TxHWu"):
            image_urls = car_article.css("picture.NewGallery_picture__fNsZr img::attr(src)").getall()
            nombre = car_article.css("span.ListItem_title_bold__iQJRq::text").get()
            modelo = car_article.css("span.ListItem_version__5EWfi::text").get()

            for i, url in enumerate(image_urls):
                base_url = url.rsplit('/', 1)[0]
                image_urls[i] = base_url

                if len(image_urls) > 1 and image_urls[i-1] == image_urls[i]:
                    image_urls.remove(image_urls[i])

            yield {
                "Nombre": nombre.strip(),
                "Modelo": modelo.strip() if modelo else "desconocido",
                "Atributos": car_article.css("span.ListItem_subtitle__VEw08::text").get(),
                "Precio": car_article.css("div.PriceAndSeals_wrapper__BMNaJ p::text").get(),
                "Details": car_article.css("span.VehicleDetailTable_item__4n35N::text").getall(),
                "image_urls": image_urls,
            }

        if current_page < last_page:
            next_page = response.urljoin(f"?atype=C&page={current_page + 1}&source=listpage_pagination")
            yield scrapy.Request(next_page, callback=self.parse, cb_kwargs={"current_page": current_page + 1, "last_page": last_page})