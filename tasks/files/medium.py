def create_execution_context(trace_id, audit_trail=[]):
    """
    Factory function to initialize a context dictionary.
    """
    return {
        "trace_id": trace_id,
        "audit_trail": audit_trail
    }

def sanitize_task_input(raw_data):
    """Validates and cleans input strings."""
    return raw_data.strip().upper()

def internal_audit_logger(context, message):
    """Appends a timestamped-style message to the context audit trail."""
    context["audit_trail"].append(message)
    return context

def execute_worker_logic(task_name, payload):
    """
    Simulates a worker process. 
    Creates a fresh context for every unique task.
    """
    ctx = create_execution_context(trace_id=f"TRC-{task_name}")
    
    if payload > 0:
        # Branch A: Heavy processing
        for i in range(payload):
            internal_audit_logger(ctx, f"Step_{i}_Complete")
    else:
        # Branch B: Shallow processing
        internal_audit_logger(ctx, "Minimal_Execution")
        
    return ctx

def run_task_pipeline(tasks):
    """Orchestrates the flow from sanitization to execution."""
    results = []
    for name, val in tasks:
        clean_name = sanitize_task_input(name)
        # Deeply nested call where the context is generated
        context = execute_worker_logic(clean_name, val)
        results.append(context)
    return results

def get_final_system_state():
    """
    The entry point. It runs the pipeline and extracts 
    only the audit trail of the very last task.
    """
    queue = [
        ("Data_Sync", 3),    # Should have 3 steps
        ("Health_Check", 0)  # Should have 1 step ("Minimal_Execution")
    ]
    
    pipeline_results = run_task_pipeline(queue)
    
    # We only care about the last task's audit trail
    last_task_audit = pipeline_results[-1]["audit_trail"]
    return last_task_audit

def main():
    final_state = get_final_system_state()
    combined_state = " ".join(final_state)
    print(combined_state)

if __name__ == "__main__":
    main()