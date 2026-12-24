from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
import sys
import os

# Import AI module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from ai.ai_service import AIService

@require_http_methods(["POST"])
def process_ticket(request):
    try:
        import json
        data = json.loads(request.body)
        
        service = AIService()
        result = service.process_request(
            assignment_id=data.get('ticket_id', 1),
            ticket_data={
                "user_type": data.get('user_type', 'mahasiswa'),
                "description": data.get('description', ''),
                "category_id": data.get('category_id', ''),
                "service_id": data.get('service_id', '')
            }
        )
        
        return JsonResponse(result)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)