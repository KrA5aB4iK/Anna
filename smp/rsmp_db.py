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
TABLE_NAME = 'rsmp'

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
        ogrn VARCHAR(15),
        tax_name TEXT,
        operation_type VARCHAR(20), -- 'ARREARS', 'PAID', 'OKVED_MAIN', 'OKVED_ADD'
        -- Поля для недоимок (СведНедоим)
        tax_amount NUMERIC(15, 2),
        penalties NUMERIC(15, 2),
        fines NUMERIC(15, 2),
        total_arrears NUMERIC(15, 2),
        -- Поле для уплаченных налогов (СвУплСумНал)
        paid_amount NUMERIC(15, 2),
        -- Поля для ОКВЭД
        okved_code VARCHAR(20),
        okved_name TEXT,
        okved_version VARCHAR(10),
        -- Дополнительные поля для ИП
        last_name VARCHAR(100),
        first_name VARCHAR(100),
        patronymic VARCHAR(100),
        -- Поля для места нахождения
        region_type VARCHAR(50),
        region_name VARCHAR(100),
        district_type VARCHAR(50),
        district_name VARCHAR(100),
        city_type VARCHAR(50),
        city_name VARCHAR(100),
        locality_type VARCHAR(50),
        locality_name VARCHAR(100),
        -- Поля для МСП
        date_included_msp VARCHAR(20),
        msp_type VARCHAR(10),
        msp_category VARCHAR(10),
        is_new_msp VARCHAR(10),
        is_social_enterprise VARCHAR(10),
        file_name VARCHAR(255),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    
    CREATE INDEX IF NOT EXISTS idx_inn ON {TABLE_NAME}(inn);
    CREATE INDEX IF NOT EXISTS idx_doc_id ON {TABLE_NAME}(doc_id);
    CREATE INDEX IF NOT EXISTS idx_tax_name ON {TABLE_NAME}(tax_name);
    CREATE INDEX IF NOT EXISTS idx_operation_type ON {TABLE_NAME}(operation_type);
    CREATE INDEX IF NOT EXISTS idx_okved_code ON {TABLE_NAME}(okved_code);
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
            
            # Атрибуты для МСП
            date_included_msp = document.get('ДатаВклМСП')
            msp_type = document.get('ВидСубМСП')
            msp_category = document.get('КатСубМСП')
            is_new_msp = document.get('ПризНовМСП')
            is_social_enterprise = document.get('СведСоцПред')
            
            # Данные из СведНП или ИПВклМСП
            sved_np = document.find('СведНП')
            ip_data = document.find('ИПВклМСП')
            
            org_name = None
            inn = None
            ogrn = None
            last_name = None
            first_name = None
            patronymic = None
            
            # Данные для организации
            if sved_np is not None:
                org_name = sved_np.get('НаимОрг')
                inn = sved_np.get('ИННЮЛ')
                ogrn = sved_np.get('ОГРН')
            
            # Данные для ИП
            if ip_data is not None:
                inn = ip_data.get('ИННФЛ')
                ogrn = ip_data.get('ОГРНИП')
                fio = ip_data.find('ФИОИП')
                if fio is not None:
                    last_name = fio.get('Фамилия')
                    first_name = fio.get('Имя')
                    patronymic = fio.get('Отчество')
                    if last_name and first_name:
                        org_name = f"{last_name} {first_name}"
                        if patronymic:
                            org_name += f" {patronymic}"
            
            # Данные о месте нахождения
            sved_mn = document.find('СведМН')
            region_type = None
            region_name = None
            district_type = None
            district_name = None
            city_type = None
            city_name = None
            locality_type = None
            locality_name = None
            
            if sved_mn is not None:
                region = sved_mn.find('Регион')
                if region is not None:
                    region_type = region.get('Тип')
                    region_name = region.get('Наим')
                
                district = sved_mn.find('Район')
                if district is not None:
                    district_type = district.get('Тип')
                    district_name = district.get('Наим')
                
                city = sved_mn.find('Город')
                if city is not None:
                    city_type = city.get('Тип')
                    city_name = city.get('Наим')
                
                locality = sved_mn.find('НаселПункт')
                if locality is not None:
                    locality_type = locality.get('Тип')
                    locality_name = locality.get('Наим')
            
            # Общие поля для всех записей
            common_fields = (
                doc_id,
                doc_date,
                doc_created_date,
                org_name,
                inn,
                ogrn,
                date_included_msp,
                msp_type,
                msp_category,
                is_new_msp,
                is_social_enterprise,
                region_type,
                region_name,
                district_type,
                district_name,
                city_type,
                city_name,
                locality_type,
                locality_name,
                os.path.basename(xml_file)
            )
            
            # Обрабатываем элементы СведНедоим (недоимки)
            for sved_nedoin in document.findall('СведНедоим'):
                tax_name = sved_nedoin.get('НаимНалог')
                tax_amount = float(sved_nedoin.get('СумНедНалог', '0'))
                penalties = float(sved_nedoin.get('СумПени', '0'))
                fines = float(sved_nedoin.get('СумШтраф', '0'))
                total_arrears = float(sved_nedoin.get('ОбщСумНедоим', '0'))
                
                data.append(common_fields + (
                    tax_name,
                    'ARREARS',  # operation_type
                    tax_amount,
                    penalties,
                    fines,
                    total_arrears,
                    None,  # paid_amount
                    None,  # okved_code
                    None,  # okved_name
                    None,  # okved_version
                    last_name,
                    first_name,
                    patronymic
                ))
            
            # Обрабатываем элементы СвУплСумНал (уплаченные налоги)
            for sved_uppl in document.findall('СвУплСумНал'):
                tax_name = sved_uppl.get('НаимНалог')
                paid_amount = float(sved_uppl.get('СумУплНал', '0'))
                
                data.append(common_fields + (
                    tax_name,
                    'PAID',  # operation_type
                    None,  # tax_amount
                    None,  # penalties
                    None,  # fines
                    None,  # total_arrears
                    paid_amount,
                    None,  # okved_code
                    None,  # okved_name
                    None,  # okved_version
                    last_name,
                    first_name,
                    patronymic
                ))
            
            # Обрабатываем ОКВЭД
            sved_okved = document.find('СвОКВЭД')
            if sved_okved is not None:
                # Основной ОКВЭД
                okved_main = sved_okved.find('СвОКВЭДОсн')
                if okved_main is not None:
                    data.append(common_fields + (
                        None,  # tax_name
                        'OKVED_MAIN',  # operation_type
                        None,  # tax_amount
                        None,  # penalties
                        None,  # fines
                        None,  # total_arrears
                        None,  # paid_amount
                        okved_main.get('КодОКВЭД'),
                        okved_main.get('НаимОКВЭД'),
                        okved_main.get('ВерсОКВЭД'),
                        last_name,
                        first_name,
                        patronymic
                    ))
                
                # Дополнительные ОКВЭД
                for okved_add in sved_okved.findall('СвОКВЭДДоп'):
                    data.append(common_fields + (
                        None,  # tax_name
                        'OKVED_ADD',  # operation_type
                        None,  # tax_amount
                        None,  # penalties
                        None,  # fines
                        None,  # total_arrears
                        None,  # paid_amount
                        okved_add.get('КодОКВЭД'),
                        okved_add.get('НаимОКВЭД'),
                        okved_add.get('ВерсОКВЭД'),
                        last_name,
                        first_name,
                        patronymic
                    ))
        
        print(f"  Найдено записей: {len(data)}")
        if data:
            print(f"    - Недоимки: {len([d for d in data if d[22] == 'ARREARS'])}")
            print(f"    - Уплаченные налоги: {len([d for d in data if d[22] == 'PAID'])}")
            print(f"    - Основные ОКВЭД: {len([d for d in data if d[22] == 'OKVED_MAIN'])}")
            print(f"    - Дополнительные ОКВЭД: {len([d for d in data if d[22] == 'OKVED_ADD'])}")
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
        org_name, inn, ogrn,
        date_included_msp, msp_type, msp_category, is_new_msp, is_social_enterprise,
        region_type, region_name, district_type, district_name,
        city_type, city_name, locality_type, locality_name,
        file_name,
        tax_name, operation_type,
        tax_amount, penalties, fines, total_arrears, paid_amount,
        okved_code, okved_name, okved_version,
        last_name, first_name, patronymic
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
        total_okved_main = 0
        total_okved_add = 0
        
        for xml_file in xml_files:
            print(f"\n--- Обработка: {xml_file} ---")
            
            # Парсим XML
            data = parse_xml_to_data(xml_file)
            
            # Вставляем данные
            if data:
                inserted = insert_data(conn, data, xml_file)
                total_records += inserted
                total_arrears += len([d for d in data if d[22] == 'ARREARS'])
                total_paid += len([d for d in data if d[22] == 'PAID'])
                total_okved_main += len([d for d in data if d[22] == 'OKVED_MAIN'])
                total_okved_add += len([d for d in data if d[22] == 'OKVED_ADD'])
        
        print(f"\n{'='*60}")
        print(f"ИТОГО:")
        print(f"  Обработано файлов: {len(xml_files)}")
        print(f"  Всего записей: {total_records}")
        print(f"    - Недоимки: {total_arrears}")
        print(f"    - Уплаченные налоги: {total_paid}")
        print(f"    - Основные ОКВЭД: {total_okved_main}")
        print(f"    - Дополнительные ОКВЭД: {total_okved_add}")
        print(f"{'='*60}")
        
        conn.close()
        
    except Exception as e:
        print(f"Ошибка: {e}")

def main():
    """Основная функция"""
    
    # Укажите путь к папке с XML файлами
    folder_path = r"D:\VS code projects\Аня\smp"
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