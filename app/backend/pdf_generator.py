from jinja2 import Environment, FileSystemLoader
from xhtml2pdf import pisa
import os
from datetime import datetime

class PDFGenerator:
    def __init__(self, template_dir="templates"):
        self.env = Environment(loader=FileSystemLoader(template_dir))

    def generate_report(self, data: dict, output_path: str):
        """
        data expected keys:
        - year: int
        - sales: List[dict]
        - dividends: List[dict]
        - total_gain: float
        - blocked_losses: float
        - total_dividends_gross: float
        - total_withholding: float
        """
        template = self.env.get_template("report_template.html")
        
        # Add generation metadata
        data['generation_date'] = datetime.now().strftime("%d/%m/%Y %H:%M")
        
        html_out = template.render(data)
        
        with open(output_path, "wb") as pdf_file:
            pisa_status = pisa.CreatePDF(html_out, dest=pdf_file)
            
        return not pisa_status.err
