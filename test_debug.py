import tempfile
import os
import csv
from app.services.csv_service import CSVService

with tempfile.TemporaryDirectory() as temp_dir:
    csv_path = os.path.join(temp_dir, 'test.csv')
    csv_service = CSVService()
    csv_service.documents_csv = csv_path
    
    # Append 3 documents
    for i in range(3):
        record = {
            'domain': 'GST',
            'sub_domain': 'FORM',
            'clean_text': f'Document {i}',
            'original_filename': f'doc_{i}.pdf',
            'file_hash': f'hash_{i}',
            'classification_confidence': 85,
            'processing_status': 'AUTO_APPROVED',
            'processed_timestamp': '2024-01-01T10:00:00Z',
        }
        csv_service.append_documents(record)
    
    # Check what we got
    with open(csv_path, 'r') as f:
        content = f.read()
        print('CSV Content:')
        print(content)
        print()
    
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        print(f'Number of rows: {len(rows)}')
        for i, row in enumerate(rows):
            print(f'Row {i}: hash={row.get("file_hash","")} text={row.get("clean_text","")[:20]}')
