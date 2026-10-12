--
-- PostgreSQL database dump
--

\restrict IstXZF44A7TOhKJgSGMwYQz5WbeE4g4fUfj5gbbfvP39ejkH7FXtTuTA6xH6lU0

-- Dumped from database version 18.6
-- Dumped by pg_dump version 18.6

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

DROP DATABASE db_auth;
--
-- Name: db_auth; Type: DATABASE; Schema: -; Owner: postgres
--

CREATE DATABASE db_auth WITH TEMPLATE = template0 ENCODING = 'UTF8' LOCALE_PROVIDER = libc LOCALE = 'Chinese (Simplified)_China.936';


ALTER DATABASE db_auth OWNER TO postgres;

\unrestrict IstXZF44A7TOhKJgSGMwYQz5WbeE4g4fUfj5gbbfvP39ejkH7FXtTuTA6xH6lU0
\connect db_auth
\restrict IstXZF44A7TOhKJgSGMwYQz5WbeE4g4fUfj5gbbfvP39ejkH7FXtTuTA6xH6lU0

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: taikhoan; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.taikhoan (
    id integer NOT NULL,
    username character varying(50) NOT NULL,
    password character varying(255) NOT NULL,
    ho_ten character varying(100) NOT NULL,
    sdt character varying(15),
    email character varying(100),
    so_du_kha_dung numeric(12,2) DEFAULT 0.00 NOT NULL
);


ALTER TABLE public.taikhoan OWNER TO postgres;

--
-- Name: taikhoan_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.taikhoan_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.taikhoan_id_seq OWNER TO postgres;

--
-- Name: taikhoan_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.taikhoan_id_seq OWNED BY public.taikhoan.id;


--
-- Name: taikhoan id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.taikhoan ALTER COLUMN id SET DEFAULT nextval('public.taikhoan_id_seq'::regclass);


--
-- Data for Name: taikhoan; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.taikhoan (id, username, password, ho_ten, sdt, email, so_du_kha_dung) FROM stdin;
1	admin	$2y$10$vp9F/.lWopNsHW.1/4zjx.OUCWsr.C9JspudBWueTxsOeNwU/Q.xq	admin	0909123456	huyhoang130306@gmail.com	4984999000.00
\.


--
-- Name: taikhoan_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.taikhoan_id_seq', 4, true);


--
-- Name: taikhoan taikhoan_email_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.taikhoan
    ADD CONSTRAINT taikhoan_email_key UNIQUE (email);


--
-- Name: taikhoan taikhoan_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.taikhoan
    ADD CONSTRAINT taikhoan_pkey PRIMARY KEY (id);


--
-- Name: taikhoan taikhoan_username_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.taikhoan
    ADD CONSTRAINT taikhoan_username_key UNIQUE (username);


--
-- PostgreSQL database dump complete
--

\unrestrict IstXZF44A7TOhKJgSGMwYQz5WbeE4g4fUfj5gbbfvP39ejkH7FXtTuTA6xH6lU0

