-- Exported from ubikeV2.db (schema only, no data)
-- Run this file to recreate the database structure.

CREATE TABLE taipei(
    "mday" datetime,
    "updateTime" datetime,
    "sarea" text,
    "sno" text,
    "sna" text,
    "ar" text,
    "latitude" real,
    "longitude" real,
    "act" text,
    "Quantity" integer,
    "available_rent_bikes" integer,
    "available_return_bikes" integer,
    primary key(mday,updateTime,sno)
);
