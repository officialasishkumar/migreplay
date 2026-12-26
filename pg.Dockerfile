FROM postgres:19
RUN apt-get update -qq && apt-get install -qq -y postgresql-19-pgvector >/dev/null
