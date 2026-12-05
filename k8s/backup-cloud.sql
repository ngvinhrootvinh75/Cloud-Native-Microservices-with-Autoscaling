--
-- PostgreSQL database dump
--

\restrict u9ucqZ5itAjjtlBkViuf53ll8bdZ1ZV5D7P6w146GLNfe16te1RKiHANeVZGhkp

-- Dumped from database version 15.20
-- Dumped by pg_dump version 15.20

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

ALTER TABLE IF EXISTS ONLY public.products DROP CONSTRAINT IF EXISTS products_pkey;
ALTER TABLE IF EXISTS public.products ALTER COLUMN id DROP DEFAULT;
DROP SEQUENCE IF EXISTS public.products_id_seq;
DROP TABLE IF EXISTS public.products;
SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: products; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.products (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    price numeric(10,2) NOT NULL,
    stock integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: products_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.products_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: products_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.products_id_seq OWNED BY public.products.id;


--
-- Name: products id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products ALTER COLUMN id SET DEFAULT nextval('public.products_id_seq'::regclass);


--
-- Data for Name: products; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.products (id, name, description, price, stock, created_at) FROM stdin;
1	Laptop Dell XPS 15	Laptop cao cß║Ñp cho lß║¡p tr├¼nh vi├¬n	1500.00	10	2026-12-05 14:53:17.66651
2	B├án ph├¡m c╞í Keychron K2	B├án ph├¡m c╞í kh├┤ng d├óy Bluetooth	99.99	50	2026-12-05 14:53:17.66651
3	Chuß╗Öt Logitech MX Master 3S	Chuß╗Öt c├┤ng th├íi hß╗ìc cao cß║Ñp	119.00	30	2026-12-05 14:53:17.66651
4	M├án h├¼nh Dell UltraSharp 27	M├án h├¼nh 4K hiß╗ân thß╗ï sß║»c n├⌐t	450.00	15	2026-12-05 14:53:17.66651
\.


--
-- Name: products_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.products_id_seq', 4, true);


--
-- Name: products products_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_pkey PRIMARY KEY (id);


--
-- PostgreSQL database dump complete
--

\unrestrict u9ucqZ5itAjjtlBkViuf53ll8bdZ1ZV5D7P6w146GLNfe16te1RKiHANeVZGhkp

