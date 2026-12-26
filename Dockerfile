FROM maven:3.9-eclipse-temurin-8 AS build
WORKDIR /build
COPY pom.xml .
COPY src src
RUN mvn -B -DskipTests package

FROM apache/hadoop:3.4.2
USER root
COPY conf/ /opt/hadoop/etc/hadoop/
COPY --from=build /build/target/category-count.jar /opt/project/category-count.jar
COPY docker/start.sh /opt/project/start.sh
RUN sed -i 's/\r$//' /opt/project/start.sh
ENTRYPOINT ["/bin/bash", "/opt/project/start.sh"]
