import psycopg2
from psycopg2.extras import execute_values
from lxml import etree
import os
import glob

# Конфигурация подключения к PostgreSQL
DB_CONFIG = {
    'host': 'localhost',
    'database': 'postgres',
    'user': 'postgres',
    'password': 'postgres',
    'port': 5432
}

# Название таблицы
TABLE_NAME = 'paytax'

def create_table(conn):
    """Создание таблицы в PostgreSQL"""
    
    create_table_query = f"""
    CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
        id SERIAL PRIMARY KEY,
        doc_id VARCHAR(255),
        doc_date VARCHAR(20),
        doc_created_date VARCHAR(20),
        org_name TEXT,
        inn VARCHAR(12),
        tax_name TEXT,
        operation_type VARCHAR(20), -- 'ARREARS' или 'PAID'
        -- Поля для недоимок (СведНедоим)
        tax_amount NUMERIC(15, 2),
        penalties NUMERIC(15, 2),
        fines NUMERIC(15, 2),
        total_arrears NUMERIC(15, 2),
        -- Поле для уплаченных налогов (СвУплСумНал)
        paid_amount NUMERIC(15, 2),
        file_name VARCHAR(255),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    
    CREATE INDEX IF NOT EXISTS idx_inn ON {TABLE_NAME}(inn);
    CREATE INDEX IF NOT EXISTS idx_doc_id ON {TABLE_NAME}(doc_id);
    CREATE INDEX IF NOT EXISTS idx_tax_name ON {TABLE_NAME}(tax_name);
    CREATE INDEX IF NOT EXISTS idx_operation_type ON {TABLE_NAME}(operation_type);
    """
    
    try:
        with conn.cursor() as cur:
            cur.execute(create_table_query)
            conn.commit()
            print(f"Таблица {TABLE_NAME} создана/проверена")
    except Exception as e:
        print(f"Ошибка при создании таблицы: {e}")
        conn.rollback()

def parse_xml_to_data(xml_file):
    """Парсинг XML файла в список кортежей"""
    
    print(f"Парсинг файла: {xml_file}")
    
    # Проверяем существование файла
    if not os.path.exists(xml_file):
        print(f"Файл {xml_file} не найден!")
        return []
    
    try:
        # Парсим XML
        tree = etree.parse(xml_file)
        root = tree.getroot()
        
        data = []
        
        for document in root.findall('Документ'):
            # Атрибуты документа
            doc_id = document.get('ИдДок')
            doc_date = document.get('ДатаДок')
            doc_created_date = document.get('ДатаСост')
            
            # Данные из СведНП
            sved_np = document.find('СведНП')
            org_name = sved_np.get('НаимОрг') if sved_np is not None else None
            inn = sved_np.get('ИННЮЛ') if sved_np is not None else None
            
            # Обрабатываем элементы СведНедоим (недоимки)
            for sved_nedoin in document.findall('СведНедоим'):
                tax_name = sved_nedoin.get('НаимНалог')
                tax_amount = float(sved_nedoin.get('СумНедНалог', '0'))
                penalties = float(sved_nedoin.get('СумПени', '0'))
                fines = float(sved_nedoin.get('СумШтраф', '0'))
                total_arrears = float(sved_nedoin.get('ОбщСумНедоим', '0'))
                
                data.append((
                    doc_id,
                    doc_date,
                    doc_created_date,
                    org_name,
                    inn,
                    tax_name,
                    'ARREARS',  # operation_type
                    tax_amount,
                    penalties,
                    fines,
                    total_arrears,
                    None,  # paid_amount
                    os.path.basename(xml_file)
                ))
            
            # Обрабатываем элементы СвУплСумНал (уплаченные налоги)
            for sved_uppl in document.findall('СвУплСумНал'):
                tax_name = sved_uppl.get('НаимНалог')
                paid_amount = float(sved_uppl.get('СумУплНал', '0'))
                
                data.append((
                    doc_id,
                    doc_date,
                    doc_created_date,
                    org_name,
                    inn,
                    tax_name,
                    'PAID',  # operation_type
                    None,  # tax_amount
                    None,  # penalties
                    None,  # fines
                    None,  # total_arrears
                    paid_amount,
                    os.path.basename(xml_file)
                ))
        
        print(f"  Найдено записей: {len(data)}")
        print(f"    - Недоимки: {len([d for d in data if d[6] == 'ARREARS'])}")
        print(f"    - Уплаченные налоги: {len([d for d in data if d[6] == 'PAID'])}")
        return data
        
    except Exception as e:
        print(f"Ошибка при парсинге {xml_file}: {e}")
        return []

def insert_data(conn, data, xml_file):
    """Вставка данных в PostgreSQL"""
    
    if not data:
        print(f"Нет данных для вставки из {xml_file}")
        return 0
    
    insert_query = f"""
    INSERT INTO {TABLE_NAME} (
        doc_id, doc_date, doc_created_date, 
        org_name, inn, tax_name, operation_type,
        tax_amount, penalties, fines, total_arrears, paid_amount, file_name
    ) VALUES %s
    """
    
    try:
        with conn.cursor() as cur:
            execute_values(cur, insert_query, data, page_size=1000)
            conn.commit()
            print(f"  Вставлено {len(data)} записей")
            return len(data)
    except Exception as e:
        print(f"Ошибка при вставке данных: {e}")
        conn.rollback()
        return 0

def process_single_file(xml_file):
    """Обработка одного XML файла"""
    
    print(f"\n{'='*60}")
    print(f"Обработка файла: {xml_file}")
    print(f"{'='*60}")
    
    try:
        # Подключаемся к БД
        conn = psycopg2.connect(**DB_CONFIG)
        
        # Создаем таблицу (если не существует)
        create_table(conn)
        
        # Парсим XML
        data = parse_xml_to_data(xml_file)
        
        # Вставляем данные
        if data:
            inserted = insert_data(conn, data, xml_file)
            print(f"Файл {xml_file} обработан успешно. Записей: {inserted}")
        
        conn.close()
        
    except Exception as e:
        print(f"Ошибка при обработке {xml_file}: {e}")

def process_multiple_files(xml_files):
    """Обработка нескольких XML файлов"""
    
    print(f"\n{'='*60}")
    print(f"Обработка {len(xml_files)} XML файлов")
    print(f"{'='*60}")
    
    try:
        # Подключаемся к БД
        conn = psycopg2.connect(**DB_CONFIG)
        
        # Создаем таблицу (если не существует)
        create_table(conn)
        
        total_records = 0
        total_arrears = 0
        total_paid = 0
        
        for xml_file in xml_files:
            print(f"\n--- Обработка: {xml_file} ---")
            
            # Парсим XML
            data = parse_xml_to_data(xml_file)
            
            # Вставляем данные
            if data:
                inserted = insert_data(conn, data, xml_file)
                total_records += inserted
                total_arrears += len([d for d in data if d[6] == 'ARREARS'])
                total_paid += len([d for d in data if d[6] == 'PAID'])
        
        print(f"\n{'='*60}")
        print(f"ИТОГО:")
        print(f"  Обработано файлов: {len(xml_files)}")
        print(f"  Всего записей: {total_records}")
        print(f"    - Недоимки: {total_arrears}")
        print(f"    - Уплаченные налоги: {total_paid}")
        print(f"{'='*60}")
        
        conn.close()
        
    except Exception as e:
        print(f"Ошибка: {e}")

def main():
    """Основная функция"""
    
    # Укажите путь к папке с XML файлами
    folder_path = r"D:\VS code projects\Аня\paytax"
    pattern = "*.xml"
    
    # Формируем полный путь к файлам
    search_pattern = os.path.join(folder_path, pattern)
    print(f"Поиск файлов по шаблону: {search_pattern}")
    
    # Находим все файлы
    all_xml_files = glob.glob(search_pattern)
    
    # Выводим список найденных файлов
    if all_xml_files:
        print(f"\nНайденные файлы:")
        for i, file in enumerate(all_xml_files, 1):
            print(f"  {i}. {os.path.basename(file)}")
    else:
        print(f"\nФайлы не найдены! Проверьте путь: {folder_path}")
        print(f"Существует ли папка? {os.path.exists(folder_path)}")
        
        # Показываем содержимое папки
        if os.path.exists(folder_path):
            print(f"\nСодержимое папки {folder_path}:")
            for item in os.listdir(folder_path):
                print(f"  - {item}")
        return
    
    # Обрабатываем файлы
    process_multiple_files(all_xml_files)

if __name__ == "__main__":
    main()