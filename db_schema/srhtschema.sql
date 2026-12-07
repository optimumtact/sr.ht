--
-- PostgreSQL database dump
--

\restrict 71OGXPysvB8zz3aaG6hB4NaoGXqqnLjFlYwHACPOfXOtdqv0zJqo6sQbVZJ8tJo

-- Dumped from database version 13.23 (Debian 13.23-1.pgdg13+1)
-- Dumped by pg_dump version 13.23 (Debian 13.23-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA public;


--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS 'standard public schema';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: job; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job (
    id integer NOT NULL,
    priority integer DEFAULT 100,
    status integer NOT NULL,
    tasktype integer NOT NULL,
    pickledclass bytea NOT NULL,
    metadata jsonb,
    version integer DEFAULT 1 NOT NULL,
    created timestamp without time zone,
    timeclaimed timestamp without time zone,
    processid integer
);


--
-- Name: job_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.job_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: job_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.job_id_seq OWNED BY public.job.id;


--
-- Name: job_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_log (
    id integer NOT NULL,
    job_id integer NOT NULL,
    created timestamp without time zone NOT NULL,
    level integer NOT NULL,
    message text NOT NULL
);


--
-- Name: job_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.job_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: job_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.job_log_id_seq OWNED BY public.job_log.id;


--
-- Name: pending_job; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pending_job (
    id integer NOT NULL,
    job_id integer,
    created timestamp with time zone
);


--
-- Name: pending_job_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.pending_job_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: pending_job_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.pending_job_id_seq OWNED BY public.pending_job.id;


--
-- Name: schema_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schema_migrations (
    filename character varying(255) NOT NULL,
    checksum character varying(64) NOT NULL,
    applied_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: tags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tags (
    id integer NOT NULL,
    uploadid integer NOT NULL,
    tag character varying(128) NOT NULL,
    created timestamp without time zone DEFAULT now() NOT NULL,
    tag_fts tsvector GENERATED ALWAYS AS (to_tsvector('english'::regconfig, (COALESCE(tag, ''::character varying))::text)) STORED,
    relevance double precision DEFAULT 0 NOT NULL
);


--
-- Name: tags_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.tags_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: tags_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.tags_id_seq OWNED BY public.tags.id;


--
-- Name: task_schedule; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_schedule (
    id integer NOT NULL,
    tasktype integer NOT NULL,
    cron_expression character varying(128) NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    batch_size integer,
    next_run_time timestamp without time zone NOT NULL,
    last_run_time timestamp without time zone,
    created timestamp without time zone NOT NULL,
    updated timestamp without time zone NOT NULL
);


--
-- Name: task_schedule_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.task_schedule_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: task_schedule_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.task_schedule_id_seq OWNED BY public.task_schedule.id;


--
-- Name: upload; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.upload (
    id integer NOT NULL,
    user_id integer,
    hash character varying NOT NULL,
    shorthash character varying,
    path character varying NOT NULL,
    created timestamp without time zone,
    original_name character varying(512),
    hidden boolean,
    thumbnail character varying,
    caption text,
    caption_complete boolean DEFAULT false NOT NULL,
    upload_fts tsvector GENERATED ALWAYS AS ((setweight(to_tsvector('english'::regconfig, (COALESCE(original_name, ''::character varying))::text), 'A'::"char") || setweight(to_tsvector('english'::regconfig, COALESCE(caption, ''::text)), 'B'::"char"))) STORED,
    url_key character varying NOT NULL,
    integrity_state character varying(16) DEFAULT 'ok'::character varying NOT NULL,
    integrity_detail text,
    validated_at timestamp without time zone,
    validate_next timestamp without time zone
);


--
-- Name: upload_digest; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.upload_digest (
    id integer NOT NULL,
    upload_id integer NOT NULL,
    algorithm character varying(64) NOT NULL,
    digest character varying(128) NOT NULL,
    created timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: upload_digest_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.upload_digest ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.upload_digest_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: upload_hash_conflict; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.upload_hash_conflict (
    id integer NOT NULL,
    algorithm character varying(64) NOT NULL,
    digest character varying(128) NOT NULL,
    existing_upload_id integer NOT NULL,
    conflicting_upload_id integer,
    trigger_path character varying,
    trigger_original_name character varying(512),
    trigger_user_id integer,
    context character varying(32) DEFAULT 'backfill'::character varying NOT NULL,
    created timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: upload_hash_conflict_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.upload_hash_conflict ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.upload_hash_conflict_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: upload_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.upload_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: upload_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.upload_id_seq OWNED BY public.upload.id;


--
-- Name: user; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public."user" (
    id integer NOT NULL,
    username character varying(128) NOT NULL,
    email character varying(256) NOT NULL,
    admin boolean,
    password character varying,
    created timestamp without time zone,
    "passwordReset" character varying(128),
    "passwordResetExpiry" timestamp without time zone,
    "apiKey" character varying(128),
    comments character varying(512),
    suspended boolean DEFAULT false NOT NULL,
    ai_opt_in boolean DEFAULT false NOT NULL
);


--
-- Name: user_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_id_seq OWNED BY public."user".id;


--
-- Name: job id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job ALTER COLUMN id SET DEFAULT nextval('public.job_id_seq'::regclass);


--
-- Name: job_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_log ALTER COLUMN id SET DEFAULT nextval('public.job_log_id_seq'::regclass);


--
-- Name: pending_job id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pending_job ALTER COLUMN id SET DEFAULT nextval('public.pending_job_id_seq'::regclass);


--
-- Name: tags id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tags ALTER COLUMN id SET DEFAULT nextval('public.tags_id_seq'::regclass);


--
-- Name: task_schedule id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_schedule ALTER COLUMN id SET DEFAULT nextval('public.task_schedule_id_seq'::regclass);


--
-- Name: upload id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.upload ALTER COLUMN id SET DEFAULT nextval('public.upload_id_seq'::regclass);


--
-- Name: user id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public."user" ALTER COLUMN id SET DEFAULT nextval('public.user_id_seq'::regclass);


--
-- Name: job_log job_log_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_log
    ADD CONSTRAINT job_log_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.job(id) ON DELETE CASCADE;


--
-- Name: pending_job pending_job_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pending_job
    ADD CONSTRAINT pending_job_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.job(id) ON DELETE CASCADE;


--
-- Name: tags tags_uploadid_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_uploadid_fkey FOREIGN KEY (uploadid) REFERENCES public.upload(id) ON DELETE CASCADE;


--
-- Name: upload_digest upload_digest_upload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.upload_digest
    ADD CONSTRAINT upload_digest_upload_id_fkey FOREIGN KEY (upload_id) REFERENCES public.upload(id) ON DELETE CASCADE;


--
-- Name: upload_hash_conflict upload_hash_conflict_conflicting_upload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.upload_hash_conflict
    ADD CONSTRAINT upload_hash_conflict_conflicting_upload_id_fkey FOREIGN KEY (conflicting_upload_id) REFERENCES public.upload(id) ON DELETE SET NULL;


--
-- Name: upload_hash_conflict upload_hash_conflict_existing_upload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.upload_hash_conflict
    ADD CONSTRAINT upload_hash_conflict_existing_upload_id_fkey FOREIGN KEY (existing_upload_id) REFERENCES public.upload(id) ON DELETE CASCADE;


--
-- Name: upload_hash_conflict upload_hash_conflict_trigger_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.upload_hash_conflict
    ADD CONSTRAINT upload_hash_conflict_trigger_user_id_fkey FOREIGN KEY (trigger_user_id) REFERENCES public."user"(id) ON DELETE SET NULL;


--
-- Name: upload upload_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.upload
    ADD CONSTRAINT upload_user_id_fkey FOREIGN KEY (user_id) REFERENCES public."user"(id);


--
-- Name: storage_inventory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.storage_inventory (
    path character varying NOT NULL,
    size_bytes bigint,
    modified_at timestamp without time zone,
    scanned_at timestamp without time zone NOT NULL,
    thumbnail boolean DEFAULT false NOT NULL
);

CREATE TABLE public.storage_inventory_staging (
    path character varying NOT NULL,
    size_bytes bigint,
    modified_at timestamp without time zone,
    scanned_at timestamp without time zone NOT NULL,
    thumbnail boolean DEFAULT false NOT NULL
);

CREATE TABLE public.storage_inventory_scan (
    id integer NOT NULL,
    status character varying(16) DEFAULT 'running'::character varying NOT NULL,
    started_at timestamp without time zone NOT NULL,
    completed_at timestamp without time zone,
    files_seen integer DEFAULT 0 NOT NULL,
    staging_count integer DEFAULT 0 NOT NULL,
    error_detail text
);

ALTER TABLE ONLY public.storage_inventory ADD CONSTRAINT storage_inventory_pkey PRIMARY KEY (path);
ALTER TABLE ONLY public.storage_inventory_staging ADD CONSTRAINT storage_inventory_staging_pkey PRIMARY KEY (path);
ALTER TABLE ONLY public.storage_inventory_scan ADD CONSTRAINT storage_inventory_scan_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.storage_inventory_scan ADD CONSTRAINT ck_storage_inventory_scan_status CHECK (((status)::text = ANY ((ARRAY['running'::character varying, 'complete'::character varying, 'failed'::character varying])::text[])));

CREATE INDEX ix_storage_inventory_scanned_at ON public.storage_inventory USING btree (scanned_at);
CREATE INDEX ix_storage_inventory_staging_scanned_at ON public.storage_inventory_staging USING btree (scanned_at);
CREATE INDEX ix_upload_path ON public.upload USING btree (path);
CREATE INDEX ix_upload_thumbnail ON public.upload USING btree (thumbnail);

--
-- Name: storage_inventory_scan_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.storage_inventory_scan_id_seq;


--
-- Name: storage_inventory_scan_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.storage_inventory_scan_id_seq OWNED BY public.storage_inventory_scan.id;


--
-- PostgreSQL database dump complete
--

\unrestrict 71OGXPysvB8zz3aaG6hB4NaoGXqqnLjFlYwHACPOfXOtdqv0zJqo6sQbVZJ8tJo

