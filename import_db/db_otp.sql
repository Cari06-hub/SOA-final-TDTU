--
-- PostgreSQL database dump
--

\restrict 65FjiFV2piaiXHIuWZTDKLpulWogIBLb72YdNQFAC90pZBNeESX9ZhJWlXg88QZ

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

DROP DATABASE db_otp;
--
-- Name: db_otp; Type: DATABASE; Schema: -; Owner: postgres
--

CREATE DATABASE db_otp WITH TEMPLATE = template0 ENCODING = 'UTF8' LOCALE_PROVIDER = libc LOCALE = 'Chinese (Simplified)_China.936';


ALTER DATABASE db_otp OWNER TO postgres;

\unrestrict 65FjiFV2piaiXHIuWZTDKLpulWogIBLb72YdNQFAC90pZBNeESX9ZhJWlXg88QZ
\connect db_otp
\restrict 65FjiFV2piaiXHIuWZTDKLpulWogIBLb72YdNQFAC90pZBNeESX9ZhJWlXg88QZ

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
-- Name: paymentotp; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.paymentotp (
    id integer NOT NULL,
    ma_gd character varying(50) NOT NULL,
    email character varying(100) NOT NULL,
    otp_code character varying(6) NOT NULL,
    da_su_dung boolean DEFAULT false NOT NULL,
    thoi_gian_tao timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    thoi_gian_het_han timestamp without time zone NOT NULL
);


ALTER TABLE public.paymentotp OWNER TO postgres;

--
-- Name: paymentotp_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.paymentotp_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.paymentotp_id_seq OWNER TO postgres;

--
-- Name: paymentotp_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.paymentotp_id_seq OWNED BY public.paymentotp.id;


--
-- Name: paymentotp id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.paymentotp ALTER COLUMN id SET DEFAULT nextval('public.paymentotp_id_seq'::regclass);


--
-- Data for Name: paymentotp; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.paymentotp (id, ma_gd, email, otp_code, da_su_dung, thoi_gian_tao, thoi_gian_het_han) FROM stdin;
1	GD_3yq2ebrviya	huyhoang130306@gmail.com	434871	t	2026-10-11 16:41:25.290703	2026-10-11 16:46:25.288789
2	GD_3yq2ebrviya	huyhoang130306@gmail.com	171733	t	2026-10-11 16:44:41.118533	2026-10-11 16:49:41.118419
3	GD_3yq2ebrviya	huyhoang130306@gmail.com	791730	t	2026-10-11 16:45:28.683265	2026-10-11 16:50:28.683173
4	GD_3yq2ebrviya	huyhoang130306@gmail.com	806739	t	2026-10-11 16:47:55.832367	2026-10-11 16:52:55.832229
5	GD_3yq2ebrviya	huyhoang130306@gmail.com	006350	t	2026-10-11 16:51:16.122187	2026-10-11 16:56:16.122069
6	GD_3yq2ebrviya	huyhoang130306@gmail.com	145565	t	2026-10-11 16:53:35.682774	2026-10-11 16:58:35.682654
7	GD_3yq2ebrviya	huyhoang130306@gmail.com	236441	t	2026-10-11 16:55:28.623828	2026-10-11 17:00:28.623711
8	GD_3yq2ebrviya	huyhoang130306@gmail.com	814740	t	2026-10-11 16:59:55.945633	2026-10-11 17:04:55.945539
9	GD_3yq2ebrviya	huyhoang130306@gmail.com	838925	t	2026-10-11 17:00:57.337686	2026-10-11 17:05:57.337592
11	GD2	huyhoang130306@gmail.com	132439	t	2026-10-11 21:24:29.177819	2026-10-11 21:29:29.177735
10	GD2	huyhoang130306@gmail.com	450485	t	2026-10-11 21:06:20.306762	2026-10-11 21:11:20.306637
12	GD3	huyhoang130306@gmail.com	750285	t	2026-10-11 21:25:02.3926	2026-10-11 21:30:02.392376
\.


--
-- Name: paymentotp_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.paymentotp_id_seq', 12, true);


--
-- Name: paymentotp paymentotp_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.paymentotp
    ADD CONSTRAINT paymentotp_pkey PRIMARY KEY (id);


--
-- Name: idx_active_otp; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_active_otp ON public.paymentotp USING btree (otp_code, da_su_dung, thoi_gian_het_han);


--
-- Name: idx_payment_tx; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_payment_tx ON public.paymentotp USING btree (ma_gd, da_su_dung);


--
-- PostgreSQL database dump complete
--

\unrestrict 65FjiFV2piaiXHIuWZTDKLpulWogIBLb72YdNQFAC90pZBNeESX9ZhJWlXg88QZ

