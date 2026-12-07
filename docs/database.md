# WildEcho AI - Database Schema

## Overview

PostgreSQL 16 database with async SQLAlchemy 2.0 ORM. All tables use UUID-like string IDs for external references and integer primary keys for internal relationships.

## Entity Relationship Diagram

```
┌─────────────┐       ┌─────────────┐       ┌─────────────┐
│   users     │       │    roles    │       │   devices   │
├─────────────┤       ├─────────────┤       ├─────────────┤
│ id (PK)     │◄──────│ id (PK)     │       │ id (PK)     │
│ email       │       │ name        │       │ device_id   │
│ username    │       │ permissions │       │ name        │
│ hashed_pwd  │       │ description │       │ auth_token  │
│ role_id (FK)│       │ created_at  │       │ last_seen   │
│ is_active   │       └─────────────┘       │ is_active   │
│ is_superuser│                               └──────┬──────┘
└─────────────┘                                      │
                                                     │
┌─────────────┐       ┌─────────────┐               │
│ forest_zones│       │  microphones│               │
├─────────────┤       ├─────────────┤               │
│ id (PK)     │       │ id (PK)     │◄──────────────┘
│ zone_id     │◄──────│ microphone_id│
│ name        │       │ device_id(FK)│
│ latitude    │       │ zone_id (FK) │
│ longitude   │       │ channel_num  │
│ habitat_type│       │ sample_rate  │
│ is_active   │       │ conn_status  │
└─────────────┘       │ stream_status│
                      │ last_heartbeat│
                      └──────────────┘
```

## Core Tables

### users
```sql
id              SERIAL PRIMARY KEY
email           VARCHAR(255) UNIQUE NOT NULL
username        VARCHAR(100) UNIQUE NOT NULL
hashed_password VARCHAR(255) NOT NULL
full_name       VARCHAR(255)
role_id         INTEGER REFERENCES roles(id)
is_active       BOOLEAN DEFAULT true
is_superuser    BOOLEAN DEFAULT false
last_login      TIMESTAMP
created_at      TIMESTAMP DEFAULT now()
updated_at      TIMESTAMP DEFAULT now()
```

### roles
```sql
id              SERIAL PRIMARY KEY
name            VARCHAR(50) UNIQUE NOT NULL  -- 'administrator', 'researcher', 'viewer'
description     VARCHAR(255)
permissions     JSONB DEFAULT '{}'
created_at      TIMESTAMP DEFAULT now()
updated_at      TIMESTAMP DEFAULT now()
```

### devices
```sql
id                  SERIAL PRIMARY KEY
device_id           VARCHAR(100) UNIQUE NOT NULL
name                VARCHAR(255) NOT NULL
device_type         VARCHAR(100) DEFAULT 'raspberry_pi'
firmware_version    VARCHAR(50)
hardware_info       JSONB DEFAULT '{}'
auth_token          VARCHAR(255)
is_active           BOOLEAN DEFAULT true
last_seen           TIMESTAMP
created_at          TIMESTAMP DEFAULT now()
updated_at          TIMESTAMP DEFAULT now()
```

### forest_zones
```sql
id                  SERIAL PRIMARY KEY
zone_id             VARCHAR(50) UNIQUE NOT NULL
name                VARCHAR(255) NOT NULL
description         TEXT
latitude            FLOAT
longitude           FLOAT
elevation_meters    FLOAT
habitat_type        VARCHAR(100)
metadata            JSONB DEFAULT '{}'
is_active           BOOLEAN DEFAULT true
created_at          TIMESTAMP DEFAULT now()
updated_at          TIMESTAMP DEFAULT now()
```

### microphones
```sql
id                      SERIAL PRIMARY KEY
microphone_id           VARCHAR(100) UNIQUE NOT NULL
device_id               INTEGER REFERENCES devices(id)
zone_id                 INTEGER REFERENCES forest_zones(id)
name                    VARCHAR(255) NOT NULL
channel_number          INTEGER DEFAULT 0
sample_rate             INTEGER DEFAULT 22050
channel_count           INTEGER DEFAULT 1
audio_format            VARCHAR(50) DEFAULT 'wav'
gain_db                 FLOAT DEFAULT 0.0
location_metadata       JSONB DEFAULT '{}'
connection_status       VARCHAR(30) DEFAULT 'offline'
stream_status           VARCHAR(30) DEFAULT 'inactive'
last_heartbeat          TIMESTAMP
last_audio_received     TIMESTAMP
total_audio_processed_seconds FLOAT DEFAULT 0.0
total_detections        INTEGER DEFAULT 0
is_enabled              BOOLEAN DEFAULT true
created_at              TIMESTAMP DEFAULT now()
updated_at              TIMESTAMP DEFAULT now()

UNIQUE(device_id, channel_number)
```

## Recording Tables

### recordings
```sql
id                      SERIAL PRIMARY KEY
recording_id            VARCHAR(100) UNIQUE NOT NULL
microphone_id           INTEGER REFERENCES microphones(id)
original_filename       VARCHAR(255) NOT NULL
stored_filename         VARCHAR(255) NOT NULL
file_path               VARCHAR(500) NOT NULL
file_size_bytes         BIGINT NOT NULL
duration_seconds        FLOAT
sample_rate             INTEGER
channel_count           INTEGER
bit_depth               INTEGER
audio_format            VARCHAR(50)
status                  VARCHAR(30) DEFAULT 'uploading'
upload_started_at       TIMESTAMP DEFAULT now()
upload_completed_at     TIMESTAMP
processing_started_at   TIMESTAMP
processing_completed_at TIMESTAMP
error_message           TEXT
metadata                JSONB DEFAULT '{}'
created_at              TIMESTAMP DEFAULT now()
updated_at              TIMESTAMP DEFAULT now()
```

### recording_channels
```sql
id                      SERIAL PRIMARY KEY
recording_id            INTEGER REFERENCES recordings(id)
channel_index           INTEGER DEFAULT 0
file_path               VARCHAR(500)
sample_rate             INTEGER
duration_seconds        FLOAT
rms_level_db            FLOAT
peak_level_db           FLOAT
metadata                JSONB DEFAULT '{}'
created_at              TIMESTAMP DEFAULT now()

UNIQUE(recording_id, channel_index)
```

### processing_jobs
```sql
id                      SERIAL PRIMARY KEY
job_id                  VARCHAR(100) UNIQUE NOT NULL
recording_id            INTEGER REFERENCES recordings(id)
job_type                VARCHAR(50) NOT NULL
status                  VARCHAR(30) DEFAULT 'pending'
current_stage           VARCHAR(50)
progress_percent        FLOAT DEFAULT 0.0
stage_progress_percent  FLOAT DEFAULT 0.0
total_stages            INTEGER DEFAULT 0
completed_stages        INTEGER DEFAULT 0
error_message           TEXT
error_details           JSONB DEFAULT '{}'
retry_count             INTEGER DEFAULT 0
max_retries             INTEGER DEFAULT 3
celery_task_id          VARCHAR(100)
started_at              TIMESTAMP
completed_at            TIMESTAMP
created_at              TIMESTAMP DEFAULT now()
updated_at              TIMESTAMP DEFAULT now()
```

## Audio Analysis Tables

### audio_segments
```sql
id                          SERIAL PRIMARY KEY
segment_id                  VARCHAR(100) UNIQUE NOT NULL
recording_id                INTEGER REFERENCES recordings(id)
channel_index               INTEGER DEFAULT 0
start_time_seconds          FLOAT NOT NULL
end_time_seconds            FLOAT NOT NULL
duration_seconds            FLOAT NOT NULL
file_path                   VARCHAR(500) NOT NULL
file_size_bytes             INTEGER
sample_rate                 INTEGER
rms_level_db                FLOAT
peak_level_db               FLOAT
spectral_centroid           FLOAT
spectral_bandwidth          FLOAT
spectral_rolloff            FLOAT
zero_crossing_rate          FLOAT
mfcc_features               FLOAT[]
mel_spectrogram_path        VARCHAR(500)
status                      VARCHAR(30) DEFAULT 'extracted'
embedding                   FLOAT[]
embedding_model             VARCHAR(100)
embedding_version           VARCHAR(50)
metadata                    JSONB DEFAULT '{}'
created_at                  TIMESTAMP DEFAULT now()
updated_at                  TIMESTAMP DEFAULT now()
```

### acoustic_patterns
```sql
id                          SERIAL PRIMARY KEY
pattern_id                  VARCHAR(100) UNIQUE NOT NULL
name                        VARCHAR(255)
description                 TEXT
cluster_id                  INTEGER
representative_segment_id   INTEGER REFERENCES audio_segments(id)
occurrence_count            INTEGER DEFAULT 0
avg_duration_seconds        FLOAT
avg_spectral_centroid       FLOAT
avg_spectral_bandwidth      FLOAT
centroid_embedding          FLOAT[]
embedding_model             VARCHAR(100)
status                      VARCHAR(30) DEFAULT 'discovered'
candidate_species_id        INTEGER REFERENCES species(id)
candidate_call_type_id      INTEGER REFERENCES call_types(id)
verified_species_id         INTEGER REFERENCES species(id)
verified_call_type_id       INTEGER REFERENCES call_types(id)
verified_by                 INTEGER REFERENCES users(id)
verified_at                 TIMESTAMP
verification_notes          TEXT
metadata                    JSONB DEFAULT '{}'
created_at                  TIMESTAMP DEFAULT now()
updated_at                  TIMESTAMP DEFAULT now()
```

### pattern_occurrences
```sql
id                      SERIAL PRIMARY KEY
pattern_id              INTEGER REFERENCES acoustic_patterns(id)
audio_segment_id        INTEGER REFERENCES audio_segments(id)
similarity_score        FLOAT
is_representative       BOOLEAN DEFAULT false
created_at              TIMESTAMP DEFAULT now()

UNIQUE(pattern_id, audio_segment_id)
```

## Species Library Tables

### species
```sql
id                      SERIAL PRIMARY KEY
species_id              VARCHAR(100) UNIQUE NOT NULL
common_name             VARCHAR(255) NOT NULL
scientific_name         VARCHAR(255) NOT NULL
local_name              VARCHAR(255)
description             TEXT
taxonomy_class          VARCHAR(100)
taxonomy_order          VARCHAR(100)
taxonomy_family         VARCHAR(100)
taxonomy_genus          VARCHAR(100)
conservation_status     VARCHAR(50)
geographic_range        TEXT
status                  VARCHAR(30) DEFAULT 'candidate'
verification_status     VARCHAR(30) DEFAULT 'unreviewed'
reference_count         INTEGER DEFAULT 0
detection_count         INTEGER DEFAULT 0
metadata                JSONB DEFAULT '{}'
created_by              INTEGER REFERENCES users(id)
verified_by             INTEGER REFERENCES users(id)
verified_at             TIMESTAMP
created_at              TIMESTAMP DEFAULT now()
updated_at              TIMESTAMP DEFAULT now()
```

### species_aliases
```sql
id                      SERIAL PRIMARY KEY
species_id              INTEGER REFERENCES species(id)
alias                   VARCHAR(255) NOT NULL
alias_type              VARCHAR(50) DEFAULT 'common'
language                VARCHAR(10) DEFAULT 'en'
is_primary              BOOLEAN DEFAULT false
created_at              TIMESTAMP DEFAULT now()

UNIQUE(species_id, alias)
```

### call_types
```sql
id                              SERIAL PRIMARY KEY
call_type_id                    VARCHAR(100) UNIQUE NOT NULL
species_id                      INTEGER REFERENCES species(id)
name                            VARCHAR(255) NOT NULL
description                     TEXT
typical_frequency_range_hz      FLOAT[]
typical_duration_seconds        FLOAT[]
is_primary                      BOOLEAN DEFAULT false
metadata                        JSONB DEFAULT '{}'
created_at                      TIMESTAMP DEFAULT now()
updated_at                      TIMESTAMP DEFAULT now()

UNIQUE(species_id, name)
```

### reference_recordings
```sql
id                          SERIAL PRIMARY KEY
reference_id                VARCHAR(100) UNIQUE NOT NULL
species_id                  INTEGER REFERENCES species(id)
call_type_id                INTEGER REFERENCES call_types(id)
audio_segment_id            INTEGER REFERENCES audio_segments(id)
source_recording_id         INTEGER REFERENCES recordings(id)
quality_score               FLOAT DEFAULT 1.0
snr_db                      FLOAT
is_primary_reference        BOOLEAN DEFAULT false
notes                       TEXT
added_by                    INTEGER REFERENCES users(id)
approved_by                 INTEGER REFERENCES users(id)
approved_at                 TIMESTAMP
created_at                  TIMESTAMP DEFAULT now()
updated_at                  TIMESTAMP DEFAULT now()
```

### embeddings_metadata
```sql
id                      SERIAL PRIMARY KEY
reference_id            VARCHAR(100) UNIQUE NOT NULL
entity_type             VARCHAR(50) NOT NULL
entity_id               INTEGER NOT NULL
embedding_vector        FLOAT[] NOT NULL
model_name              VARCHAR(100) NOT NULL
model_version           VARCHAR(50) NOT NULL
dimension               INTEGER NOT NULL
extracted_at            TIMESTAMP DEFAULT now()
metadata                JSONB DEFAULT '{}'
```

## Detection Tables

### detections
```sql
id                      SERIAL PRIMARY KEY
detection_id            VARCHAR(100) UNIQUE NOT NULL
microphone_id           INTEGER REFERENCES microphones(id)
zone_id                 INTEGER REFERENCES forest_zones(id)
audio_segment_id        INTEGER REFERENCES audio_segments(id)
start_time              TIMESTAMP NOT NULL
end_time                TIMESTAMP NOT NULL
duration_seconds        FLOAT NOT NULL
detection_method        VARCHAR(100) NOT NULL
model_version           VARCHAR(50)
overall_confidence      FLOAT
status                  VARCHAR(30) DEFAULT 'pending'
reviewed_by             INTEGER REFERENCES users(id)
reviewed_at             TIMESTAMP
review_notes            TEXT
metadata                JSONB DEFAULT '{}'
created_at              TIMESTAMP DEFAULT now()
updated_at              TIMESTAMP DEFAULT now()
```

### detection_species
```sql
id                      SERIAL PRIMARY KEY
detection_id            INTEGER REFERENCES detections(id)
species_id              INTEGER REFERENCES species(id)
call_type_id            INTEGER REFERENCES call_types(id)
confidence              FLOAT NOT NULL
similarity_score        FLOAT
is_primary              BOOLEAN DEFAULT false
match_method            VARCHAR(50)
metadata                JSONB DEFAULT '{}'
created_at              TIMESTAMP DEFAULT now()
```

## Unknown Event Tables

### unknown_events
```sql
id                              SERIAL PRIMARY KEY
event_id                        VARCHAR(100) UNIQUE NOT NULL
microphone_id                   INTEGER REFERENCES microphones(id)
zone_id                         INTEGER REFERENCES forest_zones(id)
audio_segment_id                INTEGER REFERENCES audio_segments(id)
detection_id                    INTEGER REFERENCES detections(id)
detected_at                     TIMESTAMP NOT NULL
duration_seconds                FLOAT
confidence                      FLOAT
top_matches                     JSONB DEFAULT '[]'
status                          VARCHAR(30) DEFAULT 'new'
assigned_species_id             INTEGER REFERENCES species(id)
assigned_call_type_id           INTEGER REFERENCES call_types(id)
candidate_species_name          VARCHAR(255)
candidate_call_type_name        VARCHAR(255)
review_notes                    TEXT
reviewed_by                     INTEGER REFERENCES users(id)
reviewed_at                     TIMESTAMP
metadata                        JSONB DEFAULT '{}'
created_at                      TIMESTAMP DEFAULT now()
updated_at                      TIMESTAMP DEFAULT now()
```

### researcher_identifications
```sql
id                              SERIAL PRIMARY KEY
identification_id               VARCHAR(100) UNIQUE NOT NULL
unknown_event_id                INTEGER REFERENCES unknown_events(id)
researcher_id                   INTEGER REFERENCES users(id)
identified_species_id           INTEGER REFERENCES species(id)
identified_call_type_id         INTEGER REFERENCES call_types(id)
new_species_proposed            BOOLEAN DEFAULT false
proposed_common_name            VARCHAR(255)
proposed_scientific_name        VARCHAR(255)
proposed_call_type_name         VARCHAR(255)
confidence_level                VARCHAR(50)
notes                           TEXT
supporting_evidence             JSONB DEFAULT '[]'
status                          VARCHAR(50) DEFAULT 'submitted'
reviewed_by                     INTEGER REFERENCES users(id)
reviewed_at                     TIMESTAMP
review_decision                 VARCHAR(50)
review_notes                    TEXT
created_at                      TIMESTAMP DEFAULT now()
updated_at                      TIMESTAMP DEFAULT now()
```

## Model Management Tables

### model_versions
```sql
id                              SERIAL PRIMARY KEY
version                         VARCHAR(50) UNIQUE NOT NULL
model_name                      VARCHAR(100) NOT NULL
model_type                      VARCHAR(50) NOT NULL
framework                       VARCHAR(50)
architecture                    VARCHAR(100)
model_path                      VARCHAR(500)
config_path                     VARCHAR(500)
labels_path                     VARCHAR(500)
supported_species               JSONB DEFAULT '[]'
supported_call_types            JSONB DEFAULT '[]'
input_sample_rate               INTEGER
input_channels                  INTEGER
input_duration_seconds          FLOAT
status                          VARCHAR(30) DEFAULT 'training'
is_production                   BOOLEAN DEFAULT false
training_job_id                 INTEGER REFERENCES training_jobs(id)
metrics                         JSONB DEFAULT '{}'
deployed_at                     TIMESTAMP
deprecated_at                   TIMESTAMP
metadata                        JSONB DEFAULT '{}'
created_at                      TIMESTAMP DEFAULT now()
updated_at                      TIMESTAMP DEFAULT now()
```

### model_evaluations
```sql
id                              SERIAL PRIMARY KEY
evaluation_id                   VARCHAR(100) UNIQUE NOT NULL
model_version_id                INTEGER REFERENCES model_versions(id)
dataset_name                    VARCHAR(255)
dataset_version                 VARCHAR(50)
num_samples                     INTEGER
num_species                     INTEGER
overall_accuracy                FLOAT
macro_f1                        FLOAT
weighted_f1                     FLOAT
per_class_metrics               JSONB DEFAULT '{}'
confusion_matrix                JSONB
inference_time_ms               FLOAT
evaluation_config               JSONB DEFAULT '{}'
evaluated_by                    INTEGER REFERENCES users(id)
evaluated_at                    TIMESTAMP DEFAULT now()
notes                           TEXT
```

### training_datasets
```sql
id                              SERIAL PRIMARY KEY
dataset_id                      VARCHAR(100) UNIQUE NOT NULL
name                            VARCHAR(255) NOT NULL
version                         VARCHAR(50) NOT NULL
description                     TEXT
species_list                    JSONB DEFAULT '[]'
call_types_list                 JSONB DEFAULT '[]'
total_samples                   INTEGER DEFAULT 0
total_duration_seconds          FLOAT DEFAULT 0.0
train_split                     FLOAT DEFAULT 0.7
val_split                       FLOAT DEFAULT 0.15
test_split                      FLOAT DEFAULT 0.15
split_strategy                  VARCHAR(50) DEFAULT 'recording_level'
class_distribution              JSONB DEFAULT '{}'
augmentation_config             JSONB DEFAULT '{}'
source_recordings               JSONB DEFAULT '[]'
source_reference_recordings     JSONB DEFAULT '[]'
created_by                      INTEGER REFERENCES users(id)
approved_by                     INTEGER REFERENCES users(id)
approved_at                     TIMESTAMP
is_active                       BOOLEAN DEFAULT false
metadata                        JSONB DEFAULT '{}'
created_at                      TIMESTAMP DEFAULT now()
updated_at                      TIMESTAMP DEFAULT now()

UNIQUE(name, version)
```

### training_jobs
```sql
id                              SERIAL PRIMARY KEY
job_id                          VARCHAR(100) UNIQUE NOT NULL
dataset_id                      INTEGER REFERENCES training_datasets(id)
model_name                      VARCHAR(100)
model_type                      VARCHAR(50)
base_model_version_id           INTEGER REFERENCES model_versions(id)
status                          VARCHAR(30) DEFAULT 'pending'
progress_percent                FLOAT DEFAULT 0.0
current_epoch                   INTEGER DEFAULT 0
total_epochs                    INTEGER
learning_rate                   FLOAT
batch_size                      INTEGER
optimizer                       VARCHAR(50)
loss_function                   VARCHAR(50)
training_config                 JSONB DEFAULT '{}'
train_metrics                   JSONB DEFAULT '{}'
val_metrics                     JSONB DEFAULT '{}'
test_metrics                    JSONB DEFAULT '{}'
error_message                   TEXT
started_at                      TIMESTAMP
completed_at                    TIMESTAMP
created_by                      INTEGER REFERENCES users(id)
created_at                      TIMESTAMP DEFAULT now()
updated_at                      TIMESTAMP DEFAULT now()
```

### library_versions
```sql
id                              SERIAL PRIMARY KEY
version                         VARCHAR(50) UNIQUE NOT NULL
previous_version                VARCHAR(50)
species_count                   INTEGER
call_types_count                INTEGER
reference_recordings_count      INTEGER
patterns_count                  INTEGER
embeddings_count                INTEGER
index_size_bytes                INTEGER
changes_summary                 JSONB DEFAULT '{}'
created_by                      INTEGER REFERENCES users(id)
created_at                      TIMESTAMP DEFAULT now()
```

## Audit Table

### audit_logs
```sql
id                      SERIAL PRIMARY KEY
log_id                  VARCHAR(100) UNIQUE NOT NULL
user_id                 INTEGER REFERENCES users(id)
action                  VARCHAR(100) NOT NULL
entity_type             VARCHAR(50) NOT NULL
entity_id               VARCHAR(100)
old_values              JSONB
new_values              JSONB
ip_address              VARCHAR(45)
user_agent              TEXT
request_id              VARCHAR(100)
status                  VARCHAR(20) DEFAULT 'success'
error_message           TEXT
metadata                JSONB DEFAULT '{}'
created_at              TIMESTAMP DEFAULT now()
```

## Indexes

### Performance Indexes
```sql
-- Recordings
CREATE INDEX ix_recording_microphone_status ON recordings(microphone_id, status);
CREATE INDEX ix_recording_created ON recordings(created_at);

-- Audio Segments
CREATE INDEX ix_audio_segment_recording_time ON audio_segments(recording_id, start_time_seconds);
CREATE INDEX ix_audio_segment_status ON audio_segments(status);

-- Acoustic Patterns
CREATE INDEX ix_acoustic_pattern_status ON acoustic_patterns(status);
CREATE INDEX ix_acoustic_pattern_cluster ON acoustic_patterns(cluster_id);
CREATE INDEX ix_acoustic_pattern_candidate_species ON acoustic_patterns(candidate_species_id);

-- Detections
CREATE INDEX ix_detection_microphone_time ON detections(microphone_id, start_time);
CREATE INDEX ix_detection_zone_time ON detections(zone_id, start_time);
CREATE INDEX ix_detection_status ON detections(status);

-- Detection Species
CREATE INDEX ix_detection_species_detection ON detection_species(detection_id);
CREATE INDEX ix_detection_species_species ON detection_species(species_id);

-- Unknown Events
CREATE INDEX ix_unknown_event_status ON unknown_events(status);
CREATE INDEX ix_unknown_event_microphone_time ON unknown_events(microphone_id, detected_at);
CREATE INDEX ix_unknown_event_zone_time ON unknown_events(zone_id, detected_at);

-- Microphones
CREATE INDEX ix_microphone_status ON microphones(connection_status, stream_status);
CREATE INDEX ix_microphone_zone_active ON microphones(zone_id, is_enabled);

-- Species
CREATE INDEX ix_species_status_verification ON species(status, verification_status);
CREATE INDEX ix_species_scientific_name ON species(scientific_name);

-- Processing Jobs
CREATE INDEX ix_processing_job_status ON processing_jobs(status);
CREATE INDEX ix_processing_job_recording ON processing_jobs(recording_id);

-- Audit Logs
CREATE INDEX ix_audit_log_entity ON audit_logs(entity_type, entity_id);
CREATE INDEX ix_audit_log_user_time ON audit_logs(user_id, created_at);
CREATE INDEX ix_audit_log_action_time ON audit_logs(action, created_at);

-- Embeddings
CREATE INDEX ix_embedding_entity ON embeddings_metadata(entity_type, entity_id);
CREATE INDEX ix_embedding_model ON embeddings_metadata(model_name, model_version);
```

## Migrations

Located in `backend/migrations/`. Run with Alembic:

```bash
# Create migration
alembic revision --autogenerate -m "description"

# Apply
alembic upgrade head

# Rollback
alembic downgrade -1
```

## Backup Strategy

```bash
# Full backup
pg_dump -U wildecho -h localhost wildecho > backup_$(date +%Y%m%d).sql

# Restore
psql -U wildecho -h localhost wildecho < backup_20240115.sql

# Incremental (WAL archiving)
# Configure archive_command in postgresql.conf
```