from lxml import etree

def parse_element(element, level=0):
    """Рекурсивный парсинг XML элемента"""
    indent = "  " * level
    
    # Выводим имя элемента
    print(f"{indent}Элемент: {element.tag}")
    
    # Выводим атрибуты, если есть
    if element.attrib:
        print(f"{indent}Атрибуты: {dict(element.attrib)}")
    
    # Выводим текст, если есть
    if element.text and element.text.strip():
        print(f"{indent}Текст: {element.text.strip()}")
    
    # Рекурсивно обрабатываем дочерние элементы
    for child in element:
        parse_element(child, level + 1)

# Загружаем XML
tree = etree.parse('D:\VS code projects\Аня\paytax\VO_OTKRDAN_4_9965_9965_20251001_00a3901b_43e3_4b8a_8aa8_684fc5c8e996.xml')
root = tree.getroot()

print("Структура XML:")
parse_element(root)