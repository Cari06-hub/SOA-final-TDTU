--
-- PostgreSQL database dump
--

\restrict PAAcJpDf5qdiFyLDTdkOwJ0GAR85R92eDq4XG9BRAgig0o17eJuePziCz0TSlLW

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

DROP DATABASE db_payment;
--
-- Name: db_payment; Type: DATABASE; Schema: -; Owner: postgres
--

CREATE DATABASE db_payment WITH TEMPLATE = template0 ENCODING = 'UTF8' LOCALE_PROVIDER = libc LOCALE = 'Chinese (Simplified)_China.936';


ALTER DATABASE db_payment OWNER TO postgres;

\unrestrict PAAcJpDf5qdiFyLDTdkOwJ0GAR85R92eDq4XG9BRAgig0o17eJuePziCz0TSlLW
\connect db_payment
\restrict PAAcJpDf5qdiFyLDTdkOwJ0GAR85R92eDq4XG9BRAgig0o17eJuePziCz0TSlLW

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
-- Name: giaodich; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.giaodich (
    id integer NOT NULL,
    ma_gd character varying(50) NOT NULL,
    user_id integer NOT NULL,
    ma_hp character varying(50) NOT NULL,
    so_tien bigint NOT NULL,
    trang_thai character varying(20) DEFAULT 'PROCESSING'::character varying NOT NULL,
    thoi_gian_tao timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.giaodich OWNER TO postgres;

--
-- Name: giaodich_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.giaodich_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.giaodich_id_seq OWNER TO postgres;

--
-- Name: giaodich_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.giaodich_id_seq OWNED BY public.giaodich.id;


--
-- Name: giaodich id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.giaodich ALTER COLUMN id SET DEFAULT nextval('public.giaodich_id_seq'::regclass);


--
-- Data for Name: giaodich; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.giaodich (id, ma_gd, user_id, ma_hp, so_tien, trang_thai, thoi_gian_tao) FROM stdin;
1	GD1	1	HP_52400001_HK1	12500000	PROCESSING	2026-10-11 21:04:41.248955
2	GD2	1	HP_52400116_HK1	15000000	FAILED	2026-10-11 21:06:20.080621
3	GD3	1	HP_52400116_HK1	15000000	SUCCESS	2026-10-11 21:25:02.250588
\.


--
-- Name: giaodich_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.giaodich_id_seq', 3, true);


--
-- Name: giaodich giaodich_ma_gd_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.giaodich
    ADD CONSTRAINT giaodich_ma_gd_key UNIQUE (ma_gd);


--
-- Name: giaodich giaodich_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.giaodich
    ADD CONSTRAINT giaodich_pkey PRIMARY KEY (id);


--
-- PostgreSQL database dump complete
--

\unrestrict PAAcJpDf5qdiFyLDTdkOwJ0GAR85R92eDq4XG9BRAgig0o17eJuePziCz0TSlLW

