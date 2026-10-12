--
-- PostgreSQL database dump
--

\restrict Qe9ow0C4TMFrVggjP8Dg5aggfCUbmWUrkPHNzFrTOFFNKgPMNPgAFzejfW9edy6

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

DROP DATABASE db_fee;
--
-- Name: db_fee; Type: DATABASE; Schema: -; Owner: postgres
--

CREATE DATABASE db_fee WITH TEMPLATE = template0 ENCODING = 'UTF8' LOCALE_PROVIDER = libc LOCALE = 'Chinese (Simplified)_China.936';


ALTER DATABASE db_fee OWNER TO postgres;

\unrestrict Qe9ow0C4TMFrVggjP8Dg5aggfCUbmWUrkPHNzFrTOFFNKgPMNPgAFzejfW9edy6
\connect db_fee
\restrict Qe9ow0C4TMFrVggjP8Dg5aggfCUbmWUrkPHNzFrTOFFNKgPMNPgAFzejfW9edy6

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
-- Name: hocphi; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.hocphi (
    ma_hp character varying(50) NOT NULL,
    mssv character varying(20) NOT NULL,
    so_tien_can_thanh_toan numeric(12,2) DEFAULT 0.00 NOT NULL,
    trang_thai_thanh_toan character varying(30) DEFAULT 'CHUA_THANH_TOAN'::character varying NOT NULL,
    ngay_cap_nhat timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_trang_thai_thanh_toan CHECK (((trang_thai_thanh_toan)::text = ANY ((ARRAY['CHUA_THANH_TOAN'::character varying, 'DA_THANH_TOAN'::character varying, 'DANG_XU_LY'::character varying])::text[])))
);


ALTER TABLE public.hocphi OWNER TO postgres;

--
-- Name: sinhvien; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.sinhvien (
    mssv character varying(20) NOT NULL,
    ho_ten_sv character varying(100) NOT NULL,
    ngay_tao timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.sinhvien OWNER TO postgres;

--
-- Data for Name: hocphi; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.hocphi (ma_hp, mssv, so_tien_can_thanh_toan, trang_thai_thanh_toan, ngay_cap_nhat) FROM stdin;
HP_52400001_HK1	52400001	12500000.00	CHUA_THANH_TOAN	2026-10-11 13:53:30.572165
HP_52400162_HK1	52400162	11200000.00	CHUA_THANH_TOAN	2026-10-11 13:53:30.572165
HP_52400116_HK1	52400116	15000000.00	DA_THANH_TOAN	2026-10-11 13:53:30.572165
\.


--
-- Data for Name: sinhvien; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.sinhvien (mssv, ho_ten_sv, ngay_tao) FROM stdin;
52400001	Khưu Tuấn Anh	2026-10-11 13:53:07.654803
52400116	Nguyễn Huy Hoàng	2026-10-11 13:53:07.654803
52400162	Trương Chí Thành	2026-10-11 13:53:07.654803
\.


--
-- Name: hocphi hocphi_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hocphi
    ADD CONSTRAINT hocphi_pkey PRIMARY KEY (ma_hp);


--
-- Name: sinhvien sinhvien_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.sinhvien
    ADD CONSTRAINT sinhvien_pkey PRIMARY KEY (mssv);


--
-- Name: idx_hocphi_mssv; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_hocphi_mssv ON public.hocphi USING btree (mssv);


--
-- Name: hocphi fk_hocphi_sinhvien; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.hocphi
    ADD CONSTRAINT fk_hocphi_sinhvien FOREIGN KEY (mssv) REFERENCES public.sinhvien(mssv) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--

\unrestrict Qe9ow0C4TMFrVggjP8Dg5aggfCUbmWUrkPHNzFrTOFFNKgPMNPgAFzejfW9edy6

