"""Explicit purchase selection; never place orders or infer current prices."""
import re
from backend.product_title import parse_product_title
from urllib.parse import urlsplit

RETAILERS={'www.flipkart.com':'Flipkart','flipkart.com':'Flipkart','www.amazon.in':'Amazon India','amazon.in':'Amazon India','www.croma.com':'Croma','www.reliancedigital.in':'Reliance Digital','www.vijaysales.com':'Vijay Sales'}
def retailer_link(url):
    try:
        if not isinstance(url,str) or len(url)>2000 or any(c.isspace() or ord(c)<32 for c in url):return None
        u=urlsplit(url)
        if u.scheme!='https' or u.username or u.password or u.port not in (None,443) or u.fragment or u.hostname not in RETAILERS:return None
        # Do not allow search, redirects or arbitrary retailer endpoints.
        if 'flipkart.com' in u.hostname and not (re.search(r'/p/(?:itm|[a-z0-9])[a-z0-9]+(?:/|$)',u.path,re.I) or re.fullmatch(r'/[a-z0-9-]+/p/[a-z0-9]+',u.path,re.I)):return None
        if 'amazon.in' in u.hostname and not re.search(r'/(?:dp|gp/product)/[A-Z0-9]{10}(?:/|$)',u.path,re.I):return None
        # Other retailers not integrated; only known direct product URL shapes allowed.
        if u.hostname not in {'www.flipkart.com','flipkart.com','www.amazon.in','amazon.in'}:return None
        if re.search(r'(?:^|&)(?:url|redirect|redirect_url|next|target|return|return_url|dest|destination)=',u.query,re.I):return None
        return RETAILERS[u.hostname],url
    except (ValueError,TypeError):return None

def select(product,confirmed=False):
    link=retailer_link(product.get('product_url'))
    title=parse_product_title(product.get('name'),model=product.get('model'))
    return {'display_title':product.get('display_title') or title['display_title'],'raw_title':product.get('raw_title') or product.get('name'),'title_specs':product.get('title_specs') or title['title_specs'],'model_code':product.get('model_code') or title['model_code'],'status':'confirmed' if confirmed and link else 'selected' if link else 'link_unavailable','product_id':product['id'],'name':product['name'],'price':product['price'],'currency':product['currency'],'price_kind':'historical_dataset','snapshot':product.get('snapshot'),'variant':product.get('variants') or None,'image':product.get('image'),'retailer':link[0] if link else None,'url':link[1] if confirmed and link else None,'note':'Historical listed price. Retailer determines current price, stock, delivery charges, seller and order confirmation. No order has been placed.'}
