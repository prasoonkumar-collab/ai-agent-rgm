import argparse
import asyncio
import os
import sys
import traceback
import yaml

# Ensure the local 'app' package is discoverable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.logging import setup_logging, get_logger
from app.core.config import get_settings
from app.schemas.generator import TenantOnboardingRequest, TenantRequirements
from app.services.orchestrator import orchestrate_tenant_generation

def main():
    parser = argparse.ArgumentParser(description="Multi-Agent Software Factory")
    parser.add_argument("--name", type=str, required=True, help="Name of the new tenant (e.g. Coke)")
    parser.add_argument("--context-dir", type=str, required=True, help="Path to directory containing new client files (MD, CSV, YAML)")
    parser.add_argument("--base-template", type=str, default="rich_foods", help="The logical name of the 80% Golden Blueprint to sync against")
    parser.add_argument("--factory", type=str, default="factory_config.yaml", help="Path to the global factory registry YAML")
    parser.add_argument("--debug", action="store_true", help="Enable verbose debug logging")

    args = parser.parse_args()

    # Setup environment & logging
    settings = get_settings()
    log_level = "DEBUG" if args.debug else settings.LOG_LEVEL
    setup_logging(log_level)
    logger = get_logger("cli")

    if not settings.GEMINI_API_KEY:
        logger.error("Missing GEMINI_API_KEY (or GOOGLE_API_KEY) inside .env file. Aborting.")
        sys.exit(1)

    logger.info("llm_provider", provider="gemini", model=settings.GEMINI_MODEL)

    logger.info("Starting Multi-Agent Software Factory", target_tenant=args.name, context=args.context_dir)

    # 1. Load the Global Factory Config to locate the Golden Blueprint
    try:
        with open(args.factory, "r", encoding="utf-8") as f:
            factory_data = yaml.safe_load(f)
    except Exception as e:
        logger.error(f"Failed to load factory config '{args.factory}': {e}")
        sys.exit(1)

    blueprint_dir_relative = factory_data.get("templates", {}).get(args.base_template)
    if not blueprint_dir_relative:
        logger.error(f"Base template '{args.base_template}' is not registered in factory_config.yaml.")
        sys.exit(1)
        
    blueprint_path = os.path.abspath(os.path.join(os.path.dirname(args.factory), blueprint_dir_relative))
    
    target_dir_template = factory_data.get("output_settings", {}).get("default_target_dir", "../{tenant_name}-backend")
    target_backend_dir = os.path.abspath(os.path.join(os.path.dirname(args.factory), target_dir_template.format(tenant_name=args.name.lower())))

    # 2. Ingest all Unstructured Context Files provided by the User
    raw_tenant_payload = ""
    if not os.path.isdir(args.context_dir):
         logger.error(f"Context directory '{args.context_dir}' does not exist.")
         sys.exit(1)

    # Auto-detect input files for the ingestion pipeline
    csv_path = None
    requirements_path = None
    business_context_path = None

    for filename in os.listdir(args.context_dir):
         file_path = os.path.join(args.context_dir, filename)
         if filename.endswith(".csv"):
             csv_path = os.path.abspath(file_path)
         elif filename.endswith(".yaml") or filename.endswith(".yml"):
             requirements_path = os.path.abspath(file_path)
         elif filename.endswith(".md"):
             business_context_path = os.path.abspath(file_path)

         if filename.endswith((".md", ".csv", ".yaml", ".yml", ".json")):
             with open(file_path, "r", encoding="utf-8") as rf:
                 raw_tenant_payload += f"--- FILE: {filename} ---\n{rf.read()}\n\n"

    logger.info(
        "Detected input files",
        csv=csv_path,
        requirements=requirements_path,
        business_context=business_context_path,
    )

    # 3. Create request with input file paths for the ingestion pipeline
    request = TenantOnboardingRequest(
        tenant_name=args.name,
        reference_backend_dir="",
        target_backend_dir=target_backend_dir,
        requirements=TenantRequirements(),
        csv_path=csv_path,
        requirements_path=requirements_path,
        business_context_path=business_context_path,
    )

    # 4. Trigger the Multi-Agent Flow
    logger.info("Invoking Multi-Agent Pipeline...")

    try:
        response = asyncio.run(orchestrate_tenant_generation(request, blueprint_path, raw_tenant_payload))
    except Exception as e:
        # Print full traceback for common network/auth misconfiguration debugging.
        logger.error(f"Generation Pipeline failed: {e!r}")
        logger.debug("traceback\n" + "".join(traceback.format_exception(type(e), e, e.__traceback__)))
        sys.exit(1)

    # 5. Display Results
    print("\n" + "="*60)
    print("🚀 FACTORY PIPELINE COMPLETE")
    print("="*60)
    print(f"Message: {response.message}")
    print(f"Output Directory: {response.target_directory}")
    print(f"Files Generated:  {len(response.files_generated)}")
    for file in response.files_generated:
        print(f"  - {file}")
    print("="*60 + "\n")

if __name__ == "__main__":
    main()
