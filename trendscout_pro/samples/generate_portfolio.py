from decimal import Decimal
from pathlib import Path
import csv

PRODUCTS = [('Çelik termos','Ev ve Yaşam',['500 ml Gece Mavisi','750 ml Siyah','350 ml Mercan','1 L Gümüş']),('Kablosuz şarj standı','Elektronik',['Beyaz','Grafit','Çift Cihazlı','Katlanabilir']),('Pamuklu havlu seti','Ev Tekstili',['Ekru 2’li','Antrasit 2’li','Adaçayı 4’lü','Kum Beji 4’lü']),('Seramik kupa','Mutfak',['Mat Beyaz','Lacivert','Tarçın','Zeytin Yeşili']),('Masa lambası','Aydınlatma',['Siyah','Krem','Ahşap Ayaklı','Dokunmatik']),('Düzenleyici kutu','Ev ve Yaşam',['Şeffaf Küçük','Şeffaf Büyük','Kapaklı 3’lü','Bambu Kapaklı']),('Yoga matı','Spor',['Mor 6 mm','Petrol 6 mm','Gri 8 mm','Kum 8 mm']),('Kedi mama kabı','Evcil Hayvan',['Seramik Beyaz','Seramik Mavi','Çelik Çiftli','Kaymaz Gri']),('Defter seti','Kırtasiye',['Çizgili 3’lü','Noktalı 2’li','Kareli 3’lü','Sert Kapaklı']),('Mutfak spatulası','Mutfak',['Silikon Gri','Silikon Krem','Ahşap Saplı','3’lü Set']),('Bluetooth hoparlör','Elektronik',['Gece Siyahı','Deniz Mavisi','Adaçayı','Taşınabilir Mini']),('Bez alışveriş çantası','Aksesuar',['Ekru','Çizgili','Lacivert','Katlanabilir']),('Cam saklama kabı','Mutfak',['600 ml 2’li','1 L 2’li','Kare 3’lü','Yuvarlak 3’lü']),('Banyo paspası','Ev Tekstili',['Antrasit','Ekru','Adaçayı','Kum Beji'])]
FIELDS=['sku','product_name','marketplace','category','selling_price_gross','purchase_cost_net','shipping_cost_net','packaging_cost_net','other_cost_net','vat_rate','commission_rate','target_margin','quantity_sold']
MARKETS=['Trendyol']*5+['Hepsiburada']*4+['Amazon Türkiye']*3+['Bağımsız Mağaza']*2
rows=[]
for i in range(56):
    name,category,variants=PRODUCTS[i%14]; gross=Decimal(120+60*(i%8)); vat=Decimal('.20'); commission=[Decimal('.08'),Decimal('.10'),Decimal('.15'),Decimal('.20')][i%4]; case=(i//4)%4
    shipping=Decimal(8+3*(i%6)); packaging=Decimal(2+i%4); other=Decimal(1+i%3)
    if case==3: commission=Decimal('.75')
    available=gross/(1+vat)-gross*commission-shipping-packaging-other
    purchase=max(Decimal('1'), available + [Decimal('-20'),Decimal('15'),Decimal('0'),Decimal('8')][case])
    rows.append(dict(sku=f'DEMO-{i+1:04}',product_name=f'{name} — {variants[i//14]}',marketplace=MARKETS[(i*9+i//14)%len(MARKETS)],category=category,selling_price_gross=str(gross),purchase_cost_net=str(purchase.quantize(Decimal('.01'))),shipping_cost_net=str(shipping),packaging_cost_net=str(packaging),other_cost_net=str(other),vat_rate=str(vat),commission_rate=str(commission),target_margin=['0.20','0.25','0.15','0.30'][case],quantity_sold=str(2+(i*17)%79)))
with Path(__file__).with_name('portfolio_products.csv').open('w',newline='',encoding='utf-8-sig') as file:
    writer=csv.DictWriter(file,FIELDS);writer.writeheader();writer.writerows(rows)
