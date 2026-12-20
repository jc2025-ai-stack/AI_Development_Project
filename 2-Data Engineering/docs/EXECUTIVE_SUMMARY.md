# Executive summary — BIXI + weather data platform

**For:** Director of Mobility, Ville de Montréal · **From:** Ka Ho Chan, data engineering · **Sprint 2, December 2026**

## What the platform delivers every month

Once a month, an automatic job on Google Cloud loads the latest BIXI trips and the hourly weather, checks them, and updates four tables that analysts and dashboards can use the same day:

- **Rides per day**, with the day's temperature and rain, and the average and median trip length.
- **Rides per hour of the day**, for each season.
- **Departures and arrivals per station and per day.**
- **Daily weather** for Montréal (temperature, rain, snow, wind).

Three real seasons are loaded today: 2021, 2023 and 2024, about 30 million trips. Re-running a month never creates duplicates, and every number can be traced back to the original file.

## What it shows already

- BIXI use grew strongly. From April to November, there were about 24,800 trips per day in 2021, 49,059 in 2023 and 51,906 in 2024 (+5.8 % over 2023).
- Riders behave the same way across years: the peaks are at 8 h and 17 h, the trip length did not change, and warmer days have more trips.
- 2024 had trips all year (winter service). The winter days have few trips, so yearly averages must be compared on the same months.

## What it watches

- **File format changes.** If BIXI changes the columns of its files, the monthly job stops and reports it, instead of loading wrong numbers.
- **Data quality.** Impossible trips (ending before they start, lasting over two hours, or at coordinates outside Montréal) are counted and set aside. The job stops if the checks find something the rules did not expect.
- **Changes between seasons.** A drift report compares each season with the previous one and says who should act: the data team for format changes, the analysts for behaviour changes.

## What it cannot answer yet

- **Members versus occasional users after 2021.** Since 2022, BIXI's open data no longer says whether a trip was made by a member.
- **One station over several years.** Since 2022, stations are identified only by their name, so a renamed station looks like a new one.
- **Electric versus regular bikes**, and **whether stations are full or empty**: the data has no bike type and no dock capacity.
- **2022**, which is not loaded yet.

## What to request from BIXI

1. A **trip id**, so each trip is counted exactly once.
2. A **stable station id** in the 2022+ files, with the dates when stations open, close or are renamed.
3. The **member flag**, or at least a daily count of members and occasional users.
4. The **bike type** (regular or electric).
5. The **dock capacity** of each station, or regular station status snapshots.

No personal data is stored: the BIXI open data and the weather data describe trips and places, not people.
