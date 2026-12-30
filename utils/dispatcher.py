import logging
from utils.logging_file import log_webhook_event


async def dispatch_event(event_type, data, postgres_client, delivery_id=None):
    """This function dispatches all webhook event to respective Handler class
    Args:
        event_type (_type_): Type of webhook event
        data (_type_): JSON payload
        postgres_client (_type_): postgres instace
        delivery_id (str, optional): GitHub X-GitHub-Delivery identifier for log correlation
    
    """
    try:
        module_name = f'handlers.{event_type}_handler'
        class_name = f'{event_type.capitalize()}Handler'
        module = __import__(module_name, fromlist=[class_name])
        handler_class = getattr(module, class_name)
        handler_instance = handler_class()
        log_webhook_event(
            "dispatch_started",
            event_type=event_type,
            delivery_id=delivery_id,
            payload=data,
            handler=class_name,
        )
        await handler_instance.handle_event(data, postgres_client)
        log_webhook_event(
            "dispatch_completed",
            event_type=event_type,
            delivery_id=delivery_id,
            payload=data,
            handler=class_name,
            status="ok",
        )

    except Exception as e:
        log_webhook_event(
            "dispatch_failed",
            event_type=event_type,
            delivery_id=delivery_id,
            payload=data,
            status="error",
            error=f"No handler found or handler error for event type '{event_type}': {e}",
            level=logging.ERROR,
        )
        return "Import Error"

    except :
        log_webhook_event(
            "dispatch_failed",
            event_type=event_type,
            delivery_id=delivery_id,
            payload=data,
            status="error",
            error="Unhandled server error during webhook dispatch",
            level=logging.ERROR,
        )
        return "Server Error"



