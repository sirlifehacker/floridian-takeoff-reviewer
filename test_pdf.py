#!/usr/bin/env python3
"""
Simple test script to verify PDF processing
"""

import os
import pdfplumber

def test_pdf():
    # Check current directory
    print(f"Current working directory: {os.getcwd()}")
    print(f"Files in directory: {os.listdir('.')}")
    
    # Look for PDF files
    pdf_files = [f for f in os.listdir('.') if f.lower().endswith('.pdf')]
    print(f"PDF files found: {pdf_files}")
    
    if not pdf_files:
        print("No PDF files found!")
        return
    
    # Try to open the first PDF
    pdf_path = pdf_files[0]
    print(f"\nTrying to open: {pdf_path}")
    
    try:
        with pdfplumber.open(pdf_path) as pdf:
            print(f"✅ Successfully opened PDF!")
            print(f"Number of pages: {len(pdf.pages)}")
            
            # Try to extract tables from first page
            first_page = pdf.pages[0]
            tables = first_page.extract_tables()
            print(f"Tables found on first page: {len(tables)}")
            
            if tables:
                print(f"First table has {len(tables[0])} rows")
                print(f"First row: {tables[0][0] if tables[0] else 'Empty'}")
            
    except Exception as e:
        print(f"❌ Error opening PDF: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_pdf()

