--
-- PostgreSQL database dump
--

-- Dumped from database version 14.12 (Debian 14.12-1.pgdg120+1)
-- Dumped by pg_dump version 14.12 (Debian 14.12-1.pgdg120+1)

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


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: account; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.account (
    account_id bigint DEFAULT '0'::bigint NOT NULL,
    district_id bigint DEFAULT '0'::bigint,
    frequency text,
    date date
);


--
-- Name: card; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.card (
    card_id bigint DEFAULT '0'::bigint NOT NULL,
    disp_id bigint,
    type text,
    issued date
);


--
-- Name: client; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.client (
    client_id bigint NOT NULL,
    gender text,
    birth_date date,
    district_id bigint
);


--
-- Name: disp; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.disp (
    disp_id bigint NOT NULL,
    client_id bigint,
    account_id bigint,
    type text
);


--
-- Name: district; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.district (
    district_id bigint DEFAULT '0'::bigint NOT NULL,
    a2 text,
    a3 text,
    a4 text,
    a5 text,
    a6 text,
    a7 text,
    a8 bigint,
    a9 bigint,
    a10 real,
    a11 bigint,
    a12 real,
    a13 real,
    a14 bigint,
    a15 bigint,
    a16 bigint
);


--
-- Name: loan; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.loan (
    loan_id bigint DEFAULT '0'::bigint NOT NULL,
    account_id bigint,
    date date,
    amount bigint,
    duration bigint,
    payments real,
    status text
);


--
-- Name: order; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public."order" (
    order_id bigint DEFAULT '0'::bigint NOT NULL,
    account_id bigint,
    bank_to text,
    account_to bigint,
    amount real,
    k_symbol text
);


--
-- Name: trans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trans (
    trans_id bigint DEFAULT '0'::bigint NOT NULL,
    account_id bigint DEFAULT '0'::bigint,
    date date,
    type text,
    operation text,
    amount bigint,
    balance bigint,
    k_symbol text,
    bank text,
    account bigint
);


--
-- Name: account idx_17818_account_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account
    ADD CONSTRAINT idx_17818_account_pkey PRIMARY KEY (account_id);


--
-- Name: card idx_17825_card_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.card
    ADD CONSTRAINT idx_17825_card_pkey PRIMARY KEY (card_id);


--
-- Name: client idx_17831_client_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.client
    ADD CONSTRAINT idx_17831_client_pkey PRIMARY KEY (client_id);


--
-- Name: disp idx_17836_disp_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.disp
    ADD CONSTRAINT idx_17836_disp_pkey PRIMARY KEY (disp_id);


--
-- Name: district idx_17841_district_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.district
    ADD CONSTRAINT idx_17841_district_pkey PRIMARY KEY (district_id);


--
-- Name: loan idx_17847_loan_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.loan
    ADD CONSTRAINT idx_17847_loan_pkey PRIMARY KEY (loan_id);


--
-- Name: order idx_17853_order_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public."order"
    ADD CONSTRAINT idx_17853_order_pkey PRIMARY KEY (order_id);


--
-- Name: trans idx_17859_trans_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trans
    ADD CONSTRAINT idx_17859_trans_pkey PRIMARY KEY (trans_id);


--
-- Name: account account_district_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.account
    ADD CONSTRAINT account_district_id_fkey FOREIGN KEY (district_id) REFERENCES public.district(district_id);


--
-- Name: card card_disp_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.card
    ADD CONSTRAINT card_disp_id_fkey FOREIGN KEY (disp_id) REFERENCES public.disp(disp_id);


--
-- Name: client client_district_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.client
    ADD CONSTRAINT client_district_id_fkey FOREIGN KEY (district_id) REFERENCES public.district(district_id);


--
-- Name: disp disp_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.disp
    ADD CONSTRAINT disp_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.account(account_id);


--
-- Name: disp disp_client_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.disp
    ADD CONSTRAINT disp_client_id_fkey FOREIGN KEY (client_id) REFERENCES public.client(client_id);


--
-- Name: loan loan_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.loan
    ADD CONSTRAINT loan_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.account(account_id);


--
-- Name: order order_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public."order"
    ADD CONSTRAINT order_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.account(account_id);


--
-- Name: trans trans_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trans
    ADD CONSTRAINT trans_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.account(account_id);


--
-- PostgreSQL database dump complete
--
