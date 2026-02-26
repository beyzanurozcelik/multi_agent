import re
import os
from bs4 import BeautifulSoup
import json

def clean_markdown_json(text):
    """
    LLM çıktısındaki ```json ... ``` etiketlerini temizler.
    (Senkron kalabilir, çok hızlıdır)
    """
    if not text: return ""
    text = re.sub(r'```json\s*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'```\s*', '', text)
    return text.strip()

def clean_legal_html(raw_html):
    """
    HTML etiketlerini temizler, gereksiz boşlukları atar.
    LLM'e girecek temiz metni hazırlar.
    """
    if not raw_html or not isinstance(raw_html, str): 
        return ""

    soup = BeautifulSoup(raw_html, "html.parser")
    text = soup.get_text(separator="\n")

    text = re.sub(r'\n{3,}', '\n\n', text)

    lines = [line.strip() for line in text.split('\n') if line.strip()]
    
    return "\n".join(lines)