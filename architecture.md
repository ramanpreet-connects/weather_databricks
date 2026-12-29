```mermaid
flowchart TD
 A[Open-Meteo Public API] --> B[Python Ingestion]
 B --> C[Retries / Timeout / Logging]
 C --> D[Raw JSON Bronze]
 D --> E[Clean + Validate Silver]
 E --> F[Relational Model]
 E --> G[Star Schema]
 G --> H[SQL Analytics]
 H --> I[Streamlit Dashboard]
 J[Scheduler] --> B
 G -. cloud deployment phase .-> K[Snowflake]
```