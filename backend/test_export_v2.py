
import sys
import os
# Add src to python path
sys.path.append(os.path.join(os.getcwd(), 'src'))

import asyncio
from services.export_service import get_export_service
from orchestrator.state import DocumentSection
# Import datetime to avoid attribute error if needed by service but usually standard library
from datetime import datetime

async def test_export_crash():
    print("Testing export service for specific failure cases...")
    try:
        service = get_export_service()
        
        # 1. Test with mixed sources (dict and string)
        # 2. Test with empty sources
        # 3. Test with special characters in title and headers
        
        sections = [
            DocumentSection(
                section_id="1",
                title="Test Section < > &",
                content="This has **bold** and *italic*.\n\n## Subheader with &",
                word_count=100,
                sources=["http://simple-url.com", {"url": "http://dict-url.com", "title": "Dict Source & More"}],
                quality_score=0.9,
                approved=True
            ),
            DocumentSection(
                section_id="2",
                title="Section 2",
                content="Normal content.",
                word_count=50,
                sources=None, # None check
                quality_score=0.9,
                approved=True
            )
        ]
        
        metadata = {
            "topic": "Complex & Test <Topic>",
            "target_audience": "Audience > All"
        }
        
        # Test PDF
        print("Exporting PDF...")
        # Use a unique name to avoid permission issues
        pdf_path = service.export_to_pdf(sections, metadata, f"test_crash_{datetime.now().strftime('%H%M%S')}.pdf")
        print(f"PDF exported to: {pdf_path}")
        
    except Exception as e:
        print(f"Export test FAILED with error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_export_crash())
