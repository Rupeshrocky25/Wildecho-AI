"""Initial schema

Revision ID: 20240115100000
Revises: 
Create Date: 2024-01-15 10:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '20240115100000'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create enum types
    user_role_enum = sa.Enum('administrator', 'researcher', 'viewer', name='userrole')
    user_role_enum.create(op.get_bind(), checkfirst=True)

    connection_status_enum = sa.Enum('online', 'offline', 'connecting', 'reconnecting', 'stream_unavailable', 'processing', 'error', name='connectionstatus')
    connection_status_enum.create(op.get_bind(), checkfirst=True)

    stream_status_enum = sa.Enum('active', 'inactive', 'buffering', 'error', name='streamstatus')
    stream_status_enum.create(op.get_bind(), checkfirst=True)

    recording_status_enum = sa.Enum('uploading', 'uploaded', 'processing', 'completed', 'failed', 'archived', 'deleted', name='recordingstatus')
    recording_status_enum.create(op.get_bind(), checkfirst=True)

    processing_job_status_enum = sa.Enum('pending', 'queued', 'running', 'completed', 'failed', 'cancelled', name='processingjobstatus')
    processing_job_status_enum.create(op.get_bind(), checkfirst=True)

    processing_stage_enum = sa.Enum('upload', 'decoding', 'normalization', 'chunking', 'event_detection', 'feature_extraction', 'embedding_generation', 'similarity_search', 'clustering', 'pattern_matching', 'finalizing', name='processingstage')
    processing_stage_enum.create(op.get_bind(), checkfirst=True)

    segment_status_enum = sa.Enum('extracted', 'analyzing', 'analyzed', 'clustered', 'matched', 'unknown', 'archived', name='segmentstatus')
    segment_status_enum.create(op.get_bind(), checkfirst=True)

    pattern_status_enum = sa.Enum('discovered', 'clustered', 'matched_to_species', 'candidate_species', 'verified', 'rejected', 'archived', name='patternstatus')
    pattern_status_enum.create(op.get_bind(), checkfirst=True)

    species_status_enum = sa.Enum('candidate', 'verified', 'rejected', 'archived', name='speciesstatus')
    species_status_enum.create(op.get_bind(), checkfirst=True)

    verification_status_enum = sa.Enum('unreviewed', 'candidate_identification', 'researcher_identified', 'expert_verified', 'rejected', 'archived', name='verificationstatus')
    verification_status_enum.create(op.get_bind(), checkfirst=True)

    detection_status_enum = sa.Enum('pending', 'confirmed', 'rejected', 'uncertain', name='detectionstatus')
    detection_status_enum.create(op.get_bind(), checkfirst=True)

    unknown_event_status_enum = sa.Enum('new', 'under_review', 'identified', 'linked_to_species', 'new_candidate_species', 'new_call_type', 'non_target_audio', 'uncertain', 'rejected', 'archived', name='unknowneventstatus')
    unknown_event_status_enum.create(op.get_bind(), checkfirst=True)

    model_status_enum = sa.Enum('training', 'evaluating', 'active', 'deprecated', 'failed', 'archived', name='modelstatus')
    model_status_enum.create(op.get_bind(), checkfirst=True)

    training_job_status_enum = sa.Enum('pending', 'preparing_data', 'training', 'validating', 'evaluating', 'completed', 'failed', 'cancelled', name='trainingjobstatus')
    training_job_status_enum.create(op.get_bind(), checkfirst=True)

    # Users & Roles
    op.create_table('roles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=50), nullable=False),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('permissions', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )

    op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('username', sa.String(length=100), nullable=False),
        sa.Column('hashed_password', sa.String(length=255), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=True),
        sa.Column('role_id', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_superuser', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('last_login', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
        sa.UniqueConstraint('username')
    )
    op.create_index('ix_users_email_active', 'users', ['email', 'is_active'], unique=False)

    # Devices & Zones
    op.create_table('devices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('device_id', sa.String(length=100), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('device_type', sa.String(length=100), nullable=False, server_default='raspberry_pi'),
        sa.Column('firmware_version', sa.String(length=50), nullable=True),
        sa.Column('hardware_info', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('auth_token', sa.String(length=255), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('last_seen', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('device_id')
    )

    op.create_table('forest_zones',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('zone_id', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('latitude', sa.Float(), nullable=True),
        sa.Column('longitude', sa.Float(), nullable=True),
        sa.Column('elevation_meters', sa.Float(), nullable=True),
        sa.Column('habitat_type', sa.String(length=100), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('zone_id')
    )

    op.create_table('microphones',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('microphone_id', sa.String(length=100), nullable=False),
        sa.Column('device_id', sa.Integer(), nullable=False),
        sa.Column('zone_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('channel_number', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('sample_rate', sa.Integer(), nullable=False, server_default='22050'),
        sa.Column('channel_count', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('audio_format', sa.String(length=50), nullable=False, server_default='wav'),
        sa.Column('gain_db', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('location_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('connection_status', connection_status_enum, nullable=False, server_default='offline'),
        sa.Column('stream_status', stream_status_enum, nullable=False, server_default='inactive'),
        sa.Column('last_heartbeat', sa.DateTime(), nullable=True),
        sa.Column('last_audio_received', sa.DateTime(), nullable=True),
        sa.Column('total_audio_processed_seconds', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('total_detections', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_enabled', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['device_id'], ['devices.id'], ),
        sa.ForeignKeyConstraint(['zone_id'], ['forest_zones.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('microphone_id'),
        sa.UniqueConstraint('device_id', 'channel_number', name='uq_device_channel')
    )
    op.create_index('ix_microphone_status', 'microphones', ['connection_status', 'stream_status'], unique=False)
    op.create_index('ix_microphone_zone_active', 'microphones', ['zone_id', 'is_enabled'], unique=False)

    # Recordings
    op.create_table('recordings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recording_id', sa.String(length=100), nullable=False),
        sa.Column('microphone_id', sa.Integer(), nullable=False),
        sa.Column('original_filename', sa.String(length=255), nullable=False),
        sa.Column('stored_filename', sa.String(length=255), nullable=False),
        sa.Column('file_path', sa.String(length=500), nullable=False),
        sa.Column('file_size_bytes', sa.BigInteger(), nullable=False),
        sa.Column('duration_seconds', sa.Float(), nullable=True),
        sa.Column('sample_rate', sa.Integer(), nullable=True),
        sa.Column('channel_count', sa.Integer(), nullable=True),
        sa.Column('bit_depth', sa.Integer(), nullable=True),
        sa.Column('audio_format', sa.String(length=50), nullable=True),
        sa.Column('status', recording_status_enum, nullable=False, server_default='uploading'),
        sa.Column('upload_started_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('upload_completed_at', sa.DateTime(), nullable=True),
        sa.Column('processing_started_at', sa.DateTime(), nullable=True),
        sa.Column('processing_completed_at', sa.DateTime(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['microphone_id'], ['microphones.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('recording_id')
    )
    op.create_index('ix_recording_microphone_status', 'recordings', ['microphone_id', 'status'], unique=False)
    op.create_index('ix_recording_created', 'recordings', ['created_at'], unique=False)

    op.create_table('recording_channels',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recording_id', sa.Integer(), nullable=False),
        sa.Column('channel_index', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('file_path', sa.String(length=500), nullable=True),
        sa.Column('sample_rate', sa.Integer(), nullable=False),
        sa.Column('duration_seconds', sa.Float(), nullable=False),
        sa.Column('rms_level_db', sa.Float(), nullable=True),
        sa.Column('peak_level_db', sa.Float(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['recording_id'], ['recordings.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('recording_id', 'channel_index', name='uq_recording_channel')
    )

    op.create_table('processing_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('job_id', sa.String(length=100), nullable=False),
        sa.Column('recording_id', sa.Integer(), nullable=False),
        sa.Column('job_type', sa.String(length=50), nullable=False),
        sa.Column('status', processing_job_status_enum, nullable=False, server_default='pending'),
        sa.Column('current_stage', processing_stage_enum, nullable=True),
        sa.Column('progress_percent', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('stage_progress_percent', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('total_stages', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('completed_stages', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('error_details', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('celery_task_id', sa.String(length=100), nullable=True),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['recording_id'], ['recordings.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('job_id')
    )
    op.create_index('ix_processing_job_status', 'processing_jobs', ['status'], unique=False)
    op.create_index('ix_processing_job_recording', 'processing_jobs', ['recording_id'], unique=False)

    # Audio Segments & Patterns
    op.create_table('audio_segments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('segment_id', sa.String(length=100), nullable=False),
        sa.Column('recording_id', sa.Integer(), nullable=False),
        sa.Column('channel_index', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('start_time_seconds', sa.Float(), nullable=False),
        sa.Column('end_time_seconds', sa.Float(), nullable=False),
        sa.Column('duration_seconds', sa.Float(), nullable=False),
        sa.Column('file_path', sa.String(length=500), nullable=False),
        sa.Column('file_size_bytes', sa.Integer(), nullable=True),
        sa.Column('sample_rate', sa.Integer(), nullable=False),
        sa.Column('rms_level_db', sa.Float(), nullable=False),
        sa.Column('peak_level_db', sa.Float(), nullable=False),
        sa.Column('spectral_centroid', sa.Float(), nullable=True),
        sa.Column('spectral_bandwidth', sa.Float(), nullable=True),
        sa.Column('spectral_rolloff', sa.Float(), nullable=True),
        sa.Column('zero_crossing_rate', sa.Float(), nullable=True),
        sa.Column('mfcc_features', postgresql.ARRAY(sa.Float()), nullable=True),
        sa.Column('mel_spectrogram_path', sa.String(length=500), nullable=True),
        sa.Column('status', segment_status_enum, nullable=False, server_default='extracted'),
        sa.Column('embedding', postgresql.ARRAY(sa.Float()), nullable=True),
        sa.Column('embedding_model', sa.String(length=100), nullable=True),
        sa.Column('embedding_version', sa.String(length=50), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['recording_id'], ['recordings.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('segment_id')
    )
    op.create_index('ix_audio_segment_recording_time', 'audio_segments', ['recording_id', 'start_time_seconds'], unique=False)
    op.create_index('ix_audio_segment_status', 'audio_segments', ['status'], unique=False)

    op.create_table('acoustic_patterns',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('pattern_id', sa.String(length=100), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('cluster_id', sa.Integer(), nullable=True),
        sa.Column('representative_segment_id', sa.Integer(), nullable=True),
        sa.Column('occurrence_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('avg_duration_seconds', sa.Float(), nullable=False),
        sa.Column('avg_spectral_centroid', sa.Float(), nullable=True),
        sa.Column('avg_spectral_bandwidth', sa.Float(), nullable=True),
        sa.Column('centroid_embedding', postgresql.ARRAY(sa.Float()), nullable=True),
        sa.Column('embedding_model', sa.String(length=100), nullable=True),
        sa.Column('status', pattern_status_enum, nullable=False, server_default='discovered'),
        sa.Column('candidate_species_id', sa.Integer(), nullable=True),
        sa.Column('candidate_call_type_id', sa.Integer(), nullable=True),
        sa.Column('verified_species_id', sa.Integer(), nullable=True),
        sa.Column('verified_call_type_id', sa.Integer(), nullable=True),
        sa.Column('verified_by', sa.Integer(), nullable=True),
        sa.Column('verified_at', sa.DateTime(), nullable=True),
        sa.Column('verification_notes', sa.Text(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['candidate_call_type_id'], ['call_types.id'], ),
        sa.ForeignKeyConstraint(['candidate_species_id'], ['species.id'], ),
        sa.ForeignKeyConstraint(['representative_segment_id'], ['audio_segments.id'], ),
        sa.ForeignKeyConstraint(['verified_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['verified_call_type_id'], ['call_types.id'], ),
        sa.ForeignKeyConstraint(['verified_species_id'], ['species.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('pattern_id')
    )
    op.create_index('ix_acoustic_pattern_status', 'acoustic_patterns', ['status'], unique=False)
    op.create_index('ix_acoustic_pattern_cluster', 'acoustic_patterns', ['cluster_id'], unique=False)
    op.create_index('ix_acoustic_pattern_candidate_species', 'acoustic_patterns', ['candidate_species_id'], unique=False)

    op.create_table('pattern_occurrences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('pattern_id', sa.Integer(), nullable=False),
        sa.Column('audio_segment_id', sa.Integer(), nullable=False),
        sa.Column('similarity_score', sa.Float(), nullable=False),
        sa.Column('is_representative', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['audio_segment_id'], ['audio_segments.id'], ),
        sa.ForeignKeyConstraint(['pattern_id'], ['acoustic_patterns.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('pattern_id', 'audio_segment_id', name='uq_pattern_occurrence')
    )
    op.create_index('ix_pattern_occurrence_segment', 'pattern_occurrences', ['audio_segment_id'], unique=False)

    # Species
    op.create_table('species',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('species_id', sa.String(length=100), nullable=False),
        sa.Column('common_name', sa.String(length=255), nullable=False),
        sa.Column('scientific_name', sa.String(length=255), nullable=False),
        sa.Column('local_name', sa.String(length=255), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('taxonomy_class', sa.String(length=100), nullable=True),
        sa.Column('taxonomy_order', sa.String(length=100), nullable=True),
        sa.Column('taxonomy_family', sa.String(length=100), nullable=True),
        sa.Column('taxonomy_genus', sa.String(length=100), nullable=True),
        sa.Column('conservation_status', sa.String(length=50), nullable=True),
        sa.Column('geographic_range', sa.Text(), nullable=True),
        sa.Column('status', species_status_enum, nullable=False, server_default='candidate'),
        sa.Column('verification_status', verification_status_enum, nullable=False, server_default='unreviewed'),
        sa.Column('reference_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('detection_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column('verified_by', sa.Integer(), nullable=True),
        sa.Column('verified_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['verified_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('species_id')
    )
    op.create_index('ix_species_status_verification', 'species', ['status', 'verification_status'], unique=False)
    op.create_index('ix_species_scientific_name', 'species', ['scientific_name'], unique=False)

    op.create_table('species_aliases',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('species_id', sa.Integer(), nullable=False),
        sa.Column('alias', sa.String(length=255), nullable=False),
        sa.Column('alias_type', sa.String(length=50), nullable=False, server_default='common'),
        sa.Column('language', sa.String(length=10), nullable=False, server_default='en'),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['species_id'], ['species.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('species_id', 'alias', name='uq_species_alias')
    )

    op.create_table('call_types',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('call_type_id', sa.String(length=100), nullable=False),
        sa.Column('species_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('typical_frequency_range_hz', postgresql.ARRAY(sa.Float()), nullable=True),
        sa.Column('typical_duration_seconds', postgresql.ARRAY(sa.Float()), nullable=True),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['species_id'], ['species.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('call_type_id'),
        sa.UniqueConstraint('species_id', 'name', name='uq_species_call_type')
    )

    op.create_table('reference_recordings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference_id', sa.String(length=100), nullable=False),
        sa.Column('species_id', sa.Integer(), nullable=False),
        sa.Column('call_type_id', sa.Integer(), nullable=False),
        sa.Column('audio_segment_id', sa.Integer(), nullable=False),
        sa.Column('source_recording_id', sa.Integer(), nullable=True),
        sa.Column('quality_score', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column('snr_db', sa.Float(), nullable=True),
        sa.Column('is_primary_reference', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('added_by', sa.Integer(), nullable=False),
        sa.Column('approved_by', sa.Integer(), nullable=True),
        sa.Column('approved_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['added_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['audio_segment_id'], ['audio_segments.id'], ),
        sa.ForeignKeyConstraint(['call_type_id'], ['call_types.id'], ),
        sa.ForeignKeyConstraint(['source_recording_id'], ['recordings.id'], ),
        sa.ForeignKeyConstraint(['species_id'], ['species.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference_id')
    )
    op.create_index('ix_reference_recording_species_calltype', 'reference_recordings', ['species_id', 'call_type_id'], unique=False)

    op.create_table('embeddings_metadata',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reference_id', sa.String(length=100), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=False),
        sa.Column('entity_id', sa.Integer(), nullable=False),
        sa.Column('embedding_vector', postgresql.ARRAY(sa.Float()), nullable=False),
        sa.Column('model_name', sa.String(length=100), nullable=False),
        sa.Column('model_version', sa.String(length=50), nullable=False),
        sa.Column('dimension', sa.Integer(), nullable=False),
        sa.Column('extracted_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('reference_id')
    )
    op.create_index('ix_embedding_entity', 'embeddings_metadata', ['entity_type', 'entity_id'], unique=False)
    op.create_index('ix_embedding_model', 'embeddings_metadata', ['model_name', 'model_version'], unique=False)

    # Detections
    op.create_table('detections',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('detection_id', sa.String(length=100), nullable=False),
        sa.Column('microphone_id', sa.Integer(), nullable=False),
        sa.Column('zone_id', sa.Integer(), nullable=False),
        sa.Column('audio_segment_id', sa.Integer(), nullable=True),
        sa.Column('start_time', sa.DateTime(), nullable=False),
        sa.Column('end_time', sa.DateTime(), nullable=False),
        sa.Column('duration_seconds', sa.Float(), nullable=False),
        sa.Column('detection_method', sa.String(length=100), nullable=False),
        sa.Column('model_version', sa.String(length=50), nullable=True),
        sa.Column('overall_confidence', sa.Float(), nullable=False),
        sa.Column('status', detection_status_enum, nullable=False, server_default='pending'),
        sa.Column('reviewed_by', sa.Integer(), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(), nullable=True),
        sa.Column('review_notes', sa.Text(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['audio_segment_id'], ['audio_segments.id'], ),
        sa.ForeignKeyConstraint(['microphone_id'], ['microphones.id'], ),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['zone_id'], ['forest_zones.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('detection_id')
    )
    op.create_index('ix_detection_microphone_time', 'detections', ['microphone_id', 'start_time'], unique=False)
    op.create_index('ix_detection_zone_time', 'detections', ['zone_id', 'start_time'], unique=False)
    op.create_index('ix_detection_status', 'detections', ['status'], unique=False)

    op.create_table('detection_species',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('detection_id', sa.Integer(), nullable=False),
        sa.Column('species_id', sa.Integer(), nullable=False),
        sa.Column('call_type_id', sa.Integer(), nullable=True),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('similarity_score', sa.Float(), nullable=True),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('match_method', sa.String(length=50), nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['call_type_id'], ['call_types.id'], ),
        sa.ForeignKeyConstraint(['detection_id'], ['detections.id'], ),
        sa.ForeignKeyConstraint(['species_id'], ['species.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_detection_species_detection', 'detection_species', ['detection_id'], unique=False)
    op.create_index('ix_detection_species_species', 'detection_species', ['species_id'], unique=False)

    # Unknown Events
    op.create_table('unknown_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.String(length=100), nullable=False),
        sa.Column('microphone_id', sa.Integer(), nullable=False),
        sa.Column('zone_id', sa.Integer(), nullable=False),
        sa.Column('audio_segment_id', sa.Integer(), nullable=False),
        sa.Column('detection_id', sa.Integer(), nullable=True),
        sa.Column('detected_at', sa.DateTime(), nullable=False),
        sa.Column('duration_seconds', sa.Float(), nullable=True),
        sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('top_matches', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('status', unknown_event_status_enum, nullable=False, server_default='new'),
        sa.Column('assigned_species_id', sa.Integer(), nullable=True),
        sa.Column('assigned_call_type_id', sa.Integer(), nullable=True),
        sa.Column('candidate_species_name', sa.String(length=255), nullable=True),
        sa.Column('candidate_call_type_name', sa.String(length=255), nullable=True),
        sa.Column('review_notes', sa.Text(), nullable=True),
        sa.Column('reviewed_by', sa.Integer(), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['assigned_call_type_id'], ['call_types.id'], ),
        sa.ForeignKeyConstraint(['assigned_species_id'], ['species.id'], ),
        sa.ForeignKeyConstraint(['audio_segment_id'], ['audio_segments.id'], ),
        sa.ForeignKeyConstraint(['detection_id'], ['detections.id'], ),
        sa.ForeignKeyConstraint(['microphone_id'], ['microphones.id'], ),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['zone_id'], ['forest_zones.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('event_id')
    )
    op.create_index('ix_unknown_event_status', 'unknown_events', ['status'], unique=False)
    op.create_index('ix_unknown_event_microphone_time', 'unknown_events', ['microphone_id', 'detected_at'], unique=False)
    op.create_index('ix_unknown_event_zone_time', 'unknown_events', ['zone_id', 'detected_at'], unique=False)

    op.create_table('researcher_identifications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('identification_id', sa.String(length=100), nullable=False),
        sa.Column('unknown_event_id', sa.Integer(), nullable=False),
        sa.Column('researcher_id', sa.Integer(), nullable=False),
        sa.Column('identified_species_id', sa.Integer(), nullable=True),
        sa.Column('identified_call_type_id', sa.Integer(), nullable=True),
        sa.Column('new_species_proposed', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('proposed_common_name', sa.String(length=255), nullable=True),
        sa.Column('proposed_scientific_name', sa.String(length=255), nullable=True),
        sa.Column('proposed_call_type_name', sa.String(length=255), nullable=True),
        sa.Column('confidence_level', sa.String(length=50), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('supporting_evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='submitted'),
        sa.Column('reviewed_by', sa.Integer(), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(), nullable=True),
        sa.Column('review_decision', sa.String(length=50), nullable=True),
        sa.Column('review_notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['identified_call_type_id'], ['call_types.id'], ),
        sa.ForeignKeyConstraint(['identified_species_id'], ['species.id'], ),
        sa.ForeignKeyConstraint(['researcher_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['unknown_event_id'], ['unknown_events.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('identification_id')
    )
    op.create_index('ix_researcher_identification_event', 'researcher_identifications', ['unknown_event_id'], unique=False)
    op.create_index('ix_researcher_identification_researcher', 'researcher_identifications', ['researcher_id'], unique=False)

    # Model Management
    op.create_table('model_versions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('version', sa.String(length=50), nullable=False),
        sa.Column('model_name', sa.String(length=100), nullable=False),
        sa.Column('model_type', sa.String(length=50), nullable=False),
        sa.Column('framework', sa.String(length=50), nullable=True),
        sa.Column('architecture', sa.String(length=100), nullable=True),
        sa.Column('model_path', sa.String(length=500), nullable=True),
        sa.Column('config_path', sa.String(length=500), nullable=True),
        sa.Column('labels_path', sa.String(length=500), nullable=True),
        sa.Column('supported_species', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('supported_call_types', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('input_sample_rate', sa.Integer(), nullable=False),
        sa.Column('input_channels', sa.Integer(), nullable=False),
        sa.Column('input_duration_seconds', sa.Float(), nullable=False),
        sa.Column('status', model_status_enum, nullable=False, server_default='training'),
        sa.Column('is_production', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('training_job_id', sa.Integer(), nullable=True),
        sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('deployed_at', sa.DateTime(), nullable=True),
        sa.Column('deprecated_at', sa.DateTime(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['training_job_id'], ['training_jobs.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('version')
    )
    op.create_index('ix_model_version_status', 'model_versions', ['status'], unique=False)
    op.create_index('ix_model_version_production', 'model_versions', ['is_production'], unique=False)

    op.create_table('model_evaluations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('evaluation_id', sa.String(length=100), nullable=False),
        sa.Column('model_version_id', sa.Integer(), nullable=False),
        sa.Column('dataset_name', sa.String(length=255), nullable=True),
        sa.Column('dataset_version', sa.String(length=50), nullable=True),
        sa.Column('num_samples', sa.Integer(), nullable=False),
        sa.Column('num_species', sa.Integer(), nullable=False),
        sa.Column('overall_accuracy', sa.Float(), nullable=True),
        sa.Column('macro_f1', sa.Float(), nullable=True),
        sa.Column('weighted_f1', sa.Float(), nullable=True),
        sa.Column('per_class_metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('confusion_matrix', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('inference_time_ms', sa.Float(), nullable=True),
        sa.Column('evaluation_config', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('evaluated_by', sa.Integer(), nullable=True),
        sa.Column('evaluated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['evaluated_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['model_version_id'], ['model_versions.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('evaluation_id')
    )

    op.create_table('training_datasets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dataset_id', sa.String(length=100), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('version', sa.String(length=50), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('species_list', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('call_types_list', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('total_samples', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('total_duration_seconds', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('train_split', sa.Float(), nullable=False, server_default='0.7'),
        sa.Column('val_split', sa.Float(), nullable=False, server_default='0.15'),
        sa.Column('test_split', sa.Float(), nullable=False, server_default='0.15'),
        sa.Column('split_strategy', sa.String(length=50), nullable=False, server_default='recording_level'),
        sa.Column('class_distribution', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('augmentation_config', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('source_recordings', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('source_reference_recordings', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='[]'),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column('approved_by', sa.Integer(), nullable=True),
        sa.Column('approved_at', sa.DateTime(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('dataset_id'),
        sa.UniqueConstraint('name', 'version', name='uq_dataset_version')
    )

    op.create_table('training_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('job_id', sa.String(length=100), nullable=False),
        sa.Column('dataset_id', sa.Integer(), nullable=False),
        sa.Column('model_name', sa.String(length=100), nullable=True),
        sa.Column('model_type', sa.String(length=50), nullable=True),
        sa.Column('base_model_version_id', sa.Integer(), nullable=True),
        sa.Column('status', training_job_status_enum, nullable=False, server_default='pending'),
        sa.Column('progress_percent', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('current_epoch', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('total_epochs', sa.Integer(), nullable=False),
        sa.Column('learning_rate', sa.Float(), nullable=False),
        sa.Column('batch_size', sa.Integer(), nullable=False),
        sa.Column('optimizer', sa.String(length=50), nullable=False),
        sa.Column('loss_function', sa.String(length=50), nullable=False),
        sa.Column('training_config', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('train_metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('val_metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('test_metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['base_model_version_id'], ['model_versions.id'], ),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['dataset_id'], ['training_datasets.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('job_id')
    )
    op.create_index('ix_training_job_status', 'training_jobs', ['status'], unique=False)

    op.create_table('library_versions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('version', sa.String(length=50), nullable=False),
        sa.Column('previous_version', sa.String(length=50), nullable=True),
        sa.Column('species_count', sa.Integer(), nullable=False),
        sa.Column('call_types_count', sa.Integer(), nullable=False),
        sa.Column('reference_recordings_count', sa.Integer(), nullable=False),
        sa.Column('patterns_count', sa.Integer(), nullable=False),
        sa.Column('embeddings_count', sa.Integer(), nullable=False),
        sa.Column('index_size_bytes', sa.Integer(), nullable=False),
        sa.Column('changes_summary', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('version')
    )
    op.create_index('ix_library_version_created', 'library_versions', ['created_at'], unique=False)

    # Audit Logs
    op.create_table('audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('log_id', sa.String(length=100), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=False),
        sa.Column('entity_id', sa.String(length=100), nullable=True),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='success'),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('log_id')
    )
    op.create_index('ix_audit_log_entity', 'audit_logs', ['entity_type', 'entity_id'], unique=False)
    op.create_index('ix_audit_log_user_time', 'audit_logs', ['user_id', 'created_at'], unique=False)
    op.create_index('ix_audit_log_action_time', 'audit_logs', ['action', 'created_at'], unique=False)

    # Seed default roles
    op.execute("""
        INSERT INTO roles (name, description, permissions) VALUES
        ('administrator', 'Full system access', '{"all": true}'),
        ('researcher', 'Can upload, analyze, identify species', '{"recordings": ["create", "read"], "species": ["create", "read", "update"], "detections": ["read"], "unknown_events": ["read", "update"]}'),
        ('viewer', 'Read-only access', '{"recordings": ["read"], "species": ["read"], "detections": ["read"], "unknown_events": ["read"]}')
        ON CONFLICT (name) DO NOTHING;
    """)


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('audit_logs')
    op.drop_table('library_versions')
    op.drop_table('training_jobs')
    op.drop_table('training_datasets')
    op.drop_table('model_evaluations')
    op.drop_table('model_versions')
    op.drop_table('researcher_identifications')
    op.drop_table('unknown_events')
    op.drop_table('detection_species')
    op.drop_table('detections')
    op.drop_table('embeddings_metadata')
    op.drop_table('reference_recordings')
    op.drop_table('call_types')
    op.drop_table('species_aliases')
    op.drop_table('species')
    op.drop_table('pattern_occurrences')
    op.drop_table('acoustic_patterns')
    op.drop_table('audio_segments')
    op.drop_table('processing_jobs')
    op.drop_table('recording_channels')
    op.drop_table('recordings')
    op.drop_table('microphones')
    op.drop_table('forest_zones')
    op.drop_table('devices')
    op.drop_table('users')
    op.drop_table('roles')

    # Drop enums
    for enum_name in [
        'userrole', 'connectionstatus', 'streamstatus', 'recordingstatus',
        'processingjobstatus', 'processingstage', 'segmentstatus', 'patternstatus',
        'speciesstatus', 'verificationstatus', 'detectionstatus', 'unknowneventstatus',
        'modelstatus', 'trainingjobstatus'
    ]:
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")